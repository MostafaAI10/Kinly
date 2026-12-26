"""Loads the saved LightGBM CQR bundle once and turns a request into a price recommendation."""
from __future__ import annotations

import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap

from fee_features import FEATURES, assemble_range, make_features, price_signal

LABELS = {
    "hours_per_shift": "Shift duration",
    "shift_type_code": "Shift type",
    "care_complexity_score": "Care complexity",
    "medication_count": "Medication count",
    "specialized_skill_required": "Specialized skill",
    "caregiver_experience_years": "Caregiver experience",
    "certification_count": "Certifications",
    "urgency_code": "Urgency",
    "area_tier_code": "Area tier",
}
SHOW = {
    "shift_type_code": {0: "day", 1: "night", 2: "overnight"},
    "urgency_code": {0: "standard", 1: "soon", 2: "urgent"},
    "area_tier_code": {0: "C", 1: "B", 2: "A"},
    "specialized_skill_required": {0: "not needed", 1: "needed"},
}


class FeePredictor:
    def __init__(self, artifact_dir):
        d = Path(artifact_dir)
        bundle = joblib.load(d / "fee_model_v1.joblib")
        self.models, self.qhat = bundle["models"], bundle["qhat"]
        with open(d / "fee_model_v1_metadata.json", encoding="utf-8") as fh:
            self.meta = json.load(fh)
        with open(d / "fee_reference.json", encoding="utf-8") as fh:
            self.ref = json.load(fh)
        self.version = self.meta["version"]
        self.explainer = shap.TreeExplainer(self.models["median"])  # built once at startup

    def predict(self, req: dict) -> dict:
        notes: list[str] = []
        row = dict(req)

        # Caregiver details may be unknown for a new request: use typical training values and say so
        for col, label in [("caregiver_experience_years", "experience"), ("certification_count", "certifications")]:
            if row.get(col) is None:
                row[col] = self.ref["defaults"][col]
                notes.append(f"Caregiver {label} not provided: assumed typical value {row[col]:g}.")
        lo_h, hi_h = self.ref["hours_seen"]
        if not lo_h <= row["hours_per_shift"] <= hi_h:
            notes.append(f"Shift length is outside the range seen in training ({lo_h:g}-{hi_h:g} h): less reliable.")

        hours = float(row["hours_per_shift"])
        is_flexible = row.get("shift_type") == "flexible"

        if is_flexible:
            notes.append(
                "Shift type 'flexible' was evaluated as the midpoint of day and night shifts "
                "(training data includes day, night, and overnight only)."
            )
            df_pair = pd.DataFrame([{**row, "shift_type": "day"}, {**row, "shift_type": "night"}])
            X_pair = make_features(df_pair)
            raw_rates = np.column_stack([self.models[k].predict(X_pair) for k in ("low", "median", "high")])
            avg_rates = raw_rates.mean(axis=0, keepdims=True)
            low, med, high = (float(v[0]) for v in assemble_range(avg_rates, np.array([hours]), self.qhat))
            drivers = self._drivers(X_pair, hours, flexible=True)
        else:
            df = pd.DataFrame([row])
            X = make_features(df)
            rates = np.column_stack([self.models[k].predict(X) for k in ("low", "median", "high")])
            low, med, high = (float(v[0]) for v in assemble_range(rates, df.hours_per_shift, self.qhat))
            drivers = self._drivers(X, hours, flexible=False)

        signal = None
        if row.get("proposed_rate") is not None:
            signal = price_signal(row["proposed_rate"], low, high)

        return {
            "model_version": self.version,
            "source_mode": "learned_model",
            "low": round(low),
            "median": round(med),
            "high": round(high),
            "currency": "EGP",
            "signal": signal,
            "drivers": drivers,
            "notes": notes,
        }

    def _drivers(self, X: pd.DataFrame, hours: float, top: int = 3, flexible: bool = False) -> list[str]:
        """Top SHAP drivers as short sentences (EGP per shift, vs. an average request)."""
        sv_all = np.asarray(self.explainer.shap_values(X), dtype=float)
        sv = sv_all.mean(axis=0) * hours if sv_all.ndim == 2 else sv_all * hours
        h = FEATURES.index("hours_per_shift")
        base_rate = float(np.ravel(self.explainer.expected_value)[0])
        sv[h] += (hours - self.ref["mean_hours"]) * base_rate  # more hours = bigger fee
        out: list[str] = []
        for j in np.argsort(-np.abs(sv))[:top]:
            f = FEATURES[j]
            v = X.iloc[0, j]
            if flexible and f == "shift_type_code":
                txt = "flexible (day/night midpoint)"
            elif f in SHOW:
                txt = SHOW[f][int(v)]
            else:
                txt = f"{v:g}"
            direction = "raises" if sv[j] > 0 else "lowers"
            out.append(f"{LABELS[f]} ({txt}) {direction} the fee by about {abs(sv[j]):.0f} EGP vs. an average request")
        return out
