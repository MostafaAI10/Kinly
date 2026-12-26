"""Feature definitions shared by training and inference (one code path, no train/serve skew).

Area list and distance proxy mirror backend/app/core/vocabularies.py on feature/app.
"""
from __future__ import annotations

FEATURE_SCHEMA_VERSION = "matching-features-v1"

# Exact names and ORDER expected by the model. `sign` is the monotonic constraint.
FEATURE_SPEC = [
    # name, type, sign, min, max, description
    ("specialty_coverage", "float", 1, 0, 1, "Share of required skills the caregiver covers"),
    ("availability_overlap", "float", 1, 0, 1, "Share of requested days the caregiver is available"),
    ("shift_match", "int", 1, 0, 1, "Caregiver can work the requested shift type"),
    ("distance_km", "float", -1, 0, 100, "Area-to-area distance proxy (not real geography)"),
    ("distance_ratio", "float", -1, 0, 20, "distance_km / request max_distance_km"),
    ("fee_ratio", "float", -1, 0, 100, "caregiver hourly fee / (budget_egp / hours_per_shift)"),
    ("experience_years", "float", 1, 0, 60, "Years of experience"),
    ("rating", "float", 1, 0, 5, "Average rating (training median if not yet rated)"),
    ("response_rate", "float", 1, 0, 1, "Share of requests the caregiver answers"),
    ("language_fit", "int", 1, 0, 1, "Speaks the patient's primary language"),
]
FEATURES = [f[0] for f in FEATURE_SPEC]
MONOTONE = [f[2] for f in FEATURE_SPEC]

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
SHIFT_TYPES = ("day", "night", "overnight", "flexible")

_AREAS = [
    "Nasr City", "Heliopolis", "Maadi", "New Cairo", "Zamalek", "Shubra", "Ain Shams", "Helwan",
    "Dokki", "Mohandessin", "6th of October", "Haram", "Faisal", "Sheikh Zayed", "Zagazig",
    "10th of Ramadan", "Mansoura", "Tanta", "Alexandria East", "Alexandria West", "Ismailia",
    "Suez", "Faiyum", "Beni Suef", "Minya",
]
AREA_INDEX = {a.lower(): i for i, a in enumerate(_AREAS)}


def area_distance_km(area_a: str, gov_a: str, area_b: str, gov_b: str) -> float:
    a, b = area_a.strip().lower(), area_b.strip().lower()
    if a == b:
        return 1.5
    same = gov_a.strip().lower() == gov_b.strip().lower()
    if a in AREA_INDEX and b in AREA_INDEX:
        d = abs(AREA_INDEX[a] - AREA_INDEX[b]) * 2.1 + (2.0 if same else 16.0)
        return round(min(max(d, 1.0), 55.0), 1)
    return 6.0 if same else 28.0


def pair_features(request: dict, cg: dict, medians: dict, distance_km: float | None = None) -> dict:
    """Features for one request-caregiver pair. Missing rating / fee are imputed (cold start)."""
    skills = set(request["required_skills"])
    days = set(request["requested_days"])
    shifts = set(cg["available_shift_types"])
    wanted = request["requested_shift_type"]
    langs = {x.strip() for x in cg["languages"]}
    primary = (request.get("patient_language") or "Arabic").split(";")[0].strip()
    if distance_km is None:
        distance_km = area_distance_km(request["area"], request["governorate"], cg["area"], cg["governorate"])

    fee = cg.get("hourly_fee_egp") or 0
    rate = max(1.0, request["budget_egp"] / max(1, request["hours_per_shift"]))
    fee_ratio = round(fee / rate, 3) if fee > 0 else medians["fee_ratio"]
    rating = cg.get("rating") or 0

    return {
        "specialty_coverage": round(len(skills & set(cg["specialties"])) / len(skills), 3) if skills else 1.0,
        "availability_overlap": round(len(days & set(cg["available_days"])) / len(days), 3) if days else 1.0,
        # A "flexible" request accepts any shift (same rule as the platform back end).
        "shift_match": int(wanted == "flexible" or wanted in shifts or "flexible" in shifts),
        "distance_km": float(distance_km),
        "distance_ratio": round(distance_km / max(1.0, request["max_distance_km"]), 4),
        "fee_ratio": fee_ratio,
        "experience_years": float(cg["experience_years"]),
        "rating": float(rating) if rating > 0 else medians["rating"],
        "response_rate": float(cg["response_rate"]),
        "language_fit": int(primary in langs or {"Arabic", "English"} <= langs),
    }


def is_eligible(request: dict, cg: dict, f: dict) -> bool:
    """Hard filters applied before ranking. verification_status is checked when supplied."""
    return (
        cg.get("verification_status", "verified") in (None, "verified")
        and f["distance_km"] <= request["max_distance_km"]
        and f["availability_overlap"] > 0
        and f["shift_match"] == 1
    )
