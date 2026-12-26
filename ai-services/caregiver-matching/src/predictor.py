"""Load the versioned artifact, filter, score, rank and explain."""
from __future__ import annotations

import hashlib
import json
import logging
import math
from pathlib import Path

import numpy as np
import pandas as pd
import xgboost as xgb

from baselines import platform_rule
from features import FEATURE_SCHEMA_VERSION, FEATURES, is_eligible, pair_features

log = logging.getLogger("matching")
FALLBACK_VERSION = "matching-rule-fallback-v1.0.0"
DEFAULT_MEDIANS = {"rating": 4.2, "fee_ratio": 3.5}


class Ranker:
    def __init__(self, artifact_dir: Path):
        self.meta, self.booster, self.load_error = {}, None, None
        try:
            meta = json.loads((artifact_dir / "metadata.json").read_text())
            blob = (artifact_dir / meta["model_file"]).read_bytes()
            if hashlib.sha256(blob).hexdigest() != meta["model_sha256"]:
                raise ValueError("model file does not match its recorded sha256")
            if [f["name"] for f in meta["features"]] != FEATURES or meta["feature_schema_version"] != FEATURE_SCHEMA_VERSION:
                raise ValueError("artifact feature schema differs from the code")
            if meta["algorithm"] != "xgb_ndcg":
                raise ValueError("this predictor loads XGBoost rankers only")
            booster = xgb.Booster()
            booster.load_model(bytearray(blob))
            self.meta, self.booster = meta, booster
        except Exception as exc:  # serve the rule-based fallback instead of failing
            self.load_error = f"{type(exc).__name__}: {exc}"
            log.error("model not loaded, using rule fallback: %s", self.load_error)

    @property
    def version(self) -> str:
        return self.meta.get("version", FALLBACK_VERSION)

    @property
    def source_mode(self) -> str:
        return "learned_model" if self.booster is not None else "rule_fallback"

    def rank(self, request: dict, candidates: list[dict], top_n: int, language: str = "en") -> dict:
        medians = self.meta.get("imputation_medians", DEFAULT_MEDIANS)
        eligible = []
        for cg in candidates:
            f = pair_features(request, cg, medians)
            if is_eligible(request, cg, f):
                eligible.append((cg, f))
        if not eligible:
            return {
                "model_version": self.version,
                "source_mode": self.source_mode,
                "eligible_count": 0,
                "results": [],
            }

        frame = pd.DataFrame([f for _, f in eligible])[FEATURES]
        if self.booster is not None:
            data = xgb.DMatrix(frame)
            raw = self.booster.predict(data)
            contrib = self.booster.predict(data, pred_contribs=True)[:, :-1]  # exact TreeSHAP
            curves = self.meta["score_calibration"]["curves_a_b"]
            scores = [sum(1 / (1 + math.exp(-(a * float(r) + b))) for a, b in curves) / 3 for r in raw]
        else:
            frame_rule = frame.assign(past_case_count=[c.get("past_case_count", 0) for c, _ in eligible])
            scores = raw = platform_rule(frame_rule)
            contrib = None

        # Sort on the raw score; rating then id make ties deterministic.
        order = sorted(range(len(eligible)),
                       key=lambda i: (-float(raw[i]), -eligible[i][1]["rating"], str(eligible[i][0]["caregiver_id"])))
        fees = [c["hourly_fee_egp"] for c, _ in eligible if c.get("hourly_fee_egp")]
        median_fee = float(np.median(fees)) if fees else None
        results = []
        for i in order[:top_n]:
            cg, f = eligible[i]
            results.append({
                "caregiver_id": cg["caregiver_id"],
                "score": round(float(scores[i]), 4),
                "reasons": explain(request, cg, f, None if contrib is None else contrib[i], median_fee, language),
            })
        return {
            "model_version": self.version,
            "source_mode": self.source_mode,
            "eligible_count": len(eligible),
            "results": results,
        }


def explain(request, cg, f, contrib, median_fee, language="en", limit=3) -> list[str]:
    """Short sentences for the features that raised this score most (SHAP), stated only when true."""
    ar = language == "ar"
    say = lambda en, arabic: arabic if ar else en
    facts: dict[str, str] = {}

    n = len(set(request["required_skills"]))
    m = len(set(request["required_skills"]) & set(cg["specialties"]))
    if m:
        facts["specialty_coverage"] = say(f"Covers {m} of {n} required skills", f"يغطي {m} من أصل {n} مهارات مطلوبة")
    days = len(set(request["requested_days"]))
    have = len(set(request["requested_days"]) & set(cg["available_days"]))
    if days and have:
        facts["availability_overlap"] = say(f"Available on {have} of {days} requested days",
                                            f"متاح في {have} من أصل {days} أيام مطلوبة")
    fee = cg.get("hourly_fee_egp") or 0
    if fee:
        if f["fee_ratio"] <= 1:
            facts["fee_ratio"] = say(f"Fee ({fee:g} EGP/hour) is within your budget",
                                     f"الأجر ({fee:g} جنيه للساعة) ضمن ميزانيتك")
        elif median_fee and fee < median_fee:
            facts["fee_ratio"] = say(f"Lower fee ({fee:g} EGP/hour) than most eligible caregivers, but above budget",
                                     f"أجر ({fee:g} جنيه للساعة) أقل من معظم المؤهلين لكنه أعلى من الميزانية")
    years = int(f["experience_years"])
    if years >= 3:
        facts["experience_years"] = say(f"{years} years of experience", f"خبرة {years} سنوات")
    km = f["distance_km"]
    if f["distance_ratio"] <= 0.6:
        text = say(f"About {km:.0f} km from the patient's area (estimate)", f"يبعد حوالي {km:.0f} كم عن منطقة المريض (تقديري)")
        facts["distance_ratio"] = facts["distance_km"] = text
    if (cg.get("rating") or 0) >= 4.0:
        facts["rating"] = say(f"Rated {cg['rating']:.1f} out of 5", f"تقييم {cg['rating']:.1f} من 5")
    if f["response_rate"] >= 0.8 and (cg.get("rating") or 0) > 0:
        facts["response_rate"] = say(f"Responds to {f['response_rate']:.0%} of requests",
                                     f"يستجيب لنسبة {f['response_rate']:.0%} من الطلبات")
    if f["language_fit"]:
        facts["language_fit"] = say("Speaks the patient's preferred language", "يتحدث لغة المريض المفضلة")
    facts["shift_match"] = say("Can work the requested shift", "متاح للوردية المطلوبة")

    value = {name: (float(contrib[k]) if contrib is not None else 0.0) for k, name in enumerate(FEATURES)}
    if contrib is None:
        ordered = list(facts)
    else:
        ordered = sorted((k for k in facts if value[k] > 0), key=lambda k: -value[k])
    out = list(dict.fromkeys(facts[k] for k in ordered))[:limit]
    # Always give at least two reasons, from plain matching facts.
    for k in ("specialty_coverage", "availability_overlap", "shift_match"):
        if len(out) >= 2:
            break
        if k in facts and facts[k] not in out:
            out.append(facts[k])
    return out
