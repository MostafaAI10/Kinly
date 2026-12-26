"""Loads the saved model once and turns a request into a price recommendation."""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap

from fee_features import FEATURES, assemble_range, make_features, price_signal

# Readable names for the driver sentences
LABELS = {"hours_per_shift": "Shift length", "shift_type_code": "Shift type", "care_complexity_score": "Care complexity",
          "medication_count": "Number of medications", "specialized_skill_required": "Specialized skill",
          "caregiver_experience_years": "Caregiver experience", "certification_count": "Certifications",
          "urgency_code": "Urgency", "area_tier_code": "Area tier"}
SHOW = {"shift_type_code": {0: "day", 1: "night", 2: "overnight"}, "urgency_code": {0: "standard", 1: "soon", 2: "urgent"},
        "area_tier_code": {0: "C", 1: "B", 2: "A"}, "specialized_skill_required": {0: "not needed", 1: "needed"}}


class FeePredictor:
    def __init__(self, artifact_dir):
        d = Path(artifact_dir)
        bundle = joblib.load(d / "fee_model_v1.joblib")
        self.models, self.qhat = bundle["models"], bundle["qhat"]
        self.meta = json.load(open(d / "fee_model_v1_metadata.json"))
        self.ref = json.load(open(d / "fee_reference.json"))
        self.version = self.meta["version"]
        self.explainer = shap.TreeExplainer(self.models["median"])    # built once at startup

    def predict(self, req: dict) -> dict:
        notes = []
        row = dict(req)

        # Caregiver details may be unknown for a new request: use typical training values and say so
        for col, label in [("caregiver_experience_years", "experience"), ("certification_count", "certifications")]:
            if row.get(col) is None:
                row[col] = self.ref["defaults"][col]
                notes.append(f"Caregiver {label} not provided: assumed typical value {row[col]:g}.")
        lo_h, hi_h = self.ref["hours_seen"]
        if not lo_h <= row["hours_per_shift"] <= hi_h:
            notes.append(f"Shift length is outside the range seen in training ({lo_h:g}-{hi_h:g} h): less reliable.")

        df = pd.DataFrame([row])
        X = make_features(df)
        rates = np.column_stack([self.models[k].predict(X) for k in ("low", "median", "high")])
        low, med, high = (float(v[0]) for v in assemble_range(rates, df.hours_per_shift, self.qhat))

        signal = None
        if row.get("proposed_rate") is not None:
            signal = price_signal(row["proposed_rate"], low, high)

        return {"model_version": self.version, "low": round(low), "median": round(med), "high": round(high),
                "currency": "EGP", "signal": signal, "drivers": self._drivers(X, float(df.hours_per_shift.iloc[0])),
                "notes": notes}

    def _drivers(self, X, hours, top=3):
        """Top SHAP drivers as short sentences (EGP per shift, vs. an average request)."""
        sv = self.explainer.shap_values(X)[0] * hours
        h = FEATURES.index("hours_per_shift")
        base_rate = float(np.ravel(self.explainer.expected_value)[0])
        sv[h] += (hours - self.ref["mean_hours"]) * base_rate         # more hours = bigger fee
        out = []
        for j in np.argsort(-np.abs(sv))[:top]:
            f, v = FEATURES[j], X.iloc[0, j]
            txt = SHOW[f][int(v)] if f in SHOW else f"{v:g}"
            out.append(f"{LABELS[f]} ({txt}) {'raises' if sv[j] > 0 else 'lowers'} the fee by about {abs(sv[j]):.0f} EGP vs. an average request")
        return out
