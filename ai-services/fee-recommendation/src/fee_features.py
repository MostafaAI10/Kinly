"""Shared code for training and the API (same code = no train/serve skew)."""
import numpy as np
import pandas as pd

# Ordered categories -> numbers (higher = usually costs more)
SHIFT_MAP   = {"day": 0, "night": 1, "overnight": 2}
URGENCY_MAP = {"standard": 0, "soon": 1, "urgent": 2}
TIER_MAP    = {"C": 0, "B": 1, "A": 2}

FEATURES = [
    "hours_per_shift", "shift_type_code", "care_complexity_score",
    "medication_count", "specialized_skill_required",
    "caregiver_experience_years", "certification_count",
    "urgency_code", "area_tier_code",
]

def make_features(df: pd.DataFrame) -> pd.DataFrame:
    """Raw request columns -> numeric model inputs."""
    out = pd.DataFrame(index=df.index)
    out["hours_per_shift"] = df["hours_per_shift"].astype(float)
    out["shift_type_code"] = df["shift_type"].map(SHIFT_MAP).astype(float)
    out["care_complexity_score"] = df["care_complexity_score"].astype(float)
    out["medication_count"] = df["medication_count"].astype(float)
    out["specialized_skill_required"] = df["specialized_skill_required"].astype(float)
    out["caregiver_experience_years"] = df["caregiver_experience_years"].astype(float)
    out["certification_count"] = df["certification_count"].astype(float)
    out["urgency_code"] = df["urgency"].map(URGENCY_MAP).astype(float)
    out["area_tier_code"] = df["area_tier"].map(TIER_MAP).astype(float)
    return out[FEATURES]

def assemble_range(rate_preds, hours, qhat=0.0):
    """rate_preds: (n, 3) quantile predictions in EGP/hour (low, median, high).
    Sorts them (no crossing), applies the calibration shift qhat, converts to EGP per shift."""
    r = np.sort(np.asarray(rate_preds, dtype=float), axis=1)
    lo, med, hi = r[:, 0], r[:, 1], r[:, 2]
    lo, hi = np.minimum(lo - qhat, med), np.maximum(hi + qhat, med)
    h = np.asarray(hours, dtype=float)
    return lo * h, med * h, hi * h

def price_signal(rate, low, high):
    """Compare a proposed/offered rate with the recommended range."""
    if rate < low:
        return "below"
    if rate > high:
        return "above"
    return "within"
