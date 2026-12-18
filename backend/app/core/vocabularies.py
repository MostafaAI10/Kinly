"""Controlled domain vocabularies aligned with the Kinly `Datasets` branch.

All area tiers, distance proxies, skills, conditions, certifications, shifts,
mobility levels, and complexity tiers mirror `origin/Datasets/scripts/generate_dataset.py`
so that ML services (Matching, Handoff, Fee Recommendation) remain 100% schema-compatible.
"""

from __future__ import annotations

# (area, governorate, area_tier)
EGYPT_AREAS: list[tuple[str, str, str]] = [
    ("Nasr City", "Cairo", "A"),
    ("Heliopolis", "Cairo", "A"),
    ("Maadi", "Cairo", "A"),
    ("New Cairo", "Cairo", "A"),
    ("Zamalek", "Cairo", "A"),
    ("Shubra", "Cairo", "B"),
    ("Ain Shams", "Cairo", "B"),
    ("Helwan", "Cairo", "B"),
    ("Dokki", "Giza", "A"),
    ("Mohandessin", "Giza", "A"),
    ("6th of October", "Giza", "B"),
    ("Haram", "Giza", "B"),
    ("Faisal", "Giza", "B"),
    ("Sheikh Zayed", "Giza", "A"),
    ("Zagazig", "Sharqia", "B"),
    ("10th of Ramadan", "Sharqia", "B"),
    ("Mansoura", "Dakahlia", "B"),
    ("Tanta", "Gharbia", "B"),
    ("Alexandria East", "Alexandria", "B"),
    ("Alexandria West", "Alexandria", "B"),
    ("Ismailia", "Ismailia", "B"),
    ("Suez", "Suez", "B"),
    ("Faiyum", "Faiyum", "C"),
    ("Beni Suef", "Beni Suef", "C"),
    ("Minya", "Minya", "C"),
]

AREA_LOOKUP: dict[str, tuple[str, str]] = {
    area.lower(): (governorate, tier) for area, governorate, tier in EGYPT_AREAS
}
AREA_INDEX: dict[str, int] = {area.lower(): idx for idx, (area, _, _) in enumerate(EGYPT_AREAS)}
AREA_CANONICAL_NAME: dict[str, str] = {area.lower(): area for area, _, _ in EGYPT_AREAS}

SKILLS: tuple[str, ...] = (
    "mobility_support",
    "personal_care",
    "medication_reminders",
    "dementia_care",
    "postoperative_support",
    "vital_sign_recording",
    "companionship",
    "feeding_support",
    "wound_dressing_basic",
    "night_supervision",
)

CONDITIONS: tuple[str, ...] = (
    "mobility_limitation",
    "memory_support_need",
    "diabetes_monitoring",
    "hypertension_monitoring",
    "postoperative_recovery",
    "frailty_support",
    "multiple_medications",
    "limited_independence",
)

CERTIFICATIONS: tuple[str, ...] = (
    "basic_nursing",
    "first_aid",
    "elderly_care",
    "infection_control",
    "caregiver_training",
)

WEEKDAYS: tuple[str, ...] = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
SHIFT_TYPES: tuple[str, ...] = ("day", "night", "overnight", "flexible")
MOBILITY_LEVELS: tuple[str, ...] = (
    "independent",
    "needs_some_support",
    "needs_substantial_support",
)
CARE_COMPLEXITY_LEVELS: tuple[str, ...] = ("low", "medium", "high")
AGE_BANDS: tuple[str, ...] = ("under-60", "60-69", "70-79", "80-89", "90+")
URGENCY_LEVELS: tuple[str, ...] = ("standard", "soon", "urgent")
LANGUAGES: tuple[str, ...] = ("Arabic", "English")
VISIT_EVENT_TYPES: tuple[str, ...] = (
    "routine_visit",
    "mobility_observation",
    "meal_support",
    "medication_reminder",
    "sleep_observation",
    "mood_observation",
    "vital_recording",
    "family_update",
    "shift_handover",
)
VISIT_STATUS_TAGS: tuple[str, ...] = ("unchanged", "improved", "needs_follow_up", "not_recorded")


def resolve_area_metadata(area: str, governorate: str | None = None) -> tuple[str, str, str]:
    """Return canonical (area, governorate, area_tier) for known Egyptian areas."""
    key = area.strip().lower()
    if key in AREA_LOOKUP:
        gov, tier = AREA_LOOKUP[key]
        return AREA_CANONICAL_NAME[key], gov, tier
    return area.strip(), (governorate or "Cairo").strip(), "B"


def compute_area_distance_km(
    area_a: str,
    gov_a: str,
    area_b: str,
    gov_b: str,
) -> float:
    """Deterministic area distance proxy matching the Kinly synthetic dataset convention.

    Uses the indexed area layout (same-governorate pairs are closer than cross-governorate).
    Returns distance in km in [1.0, 55.0].
    """
    a_key = area_a.strip().lower()
    b_key = area_b.strip().lower()
    if a_key == b_key:
        return 1.5
    idx_a = AREA_INDEX.get(a_key)
    idx_b = AREA_INDEX.get(b_key)
    if idx_a is not None and idx_b is not None:
        base = abs(idx_a - idx_b) * 2.1
        same_gov = gov_a.strip().lower() == gov_b.strip().lower()
        dist = base + (2.0 if same_gov else 16.0)
        return round(min(max(dist, 1.0), 55.0), 1)
    return 6.0 if gov_a.strip().lower() == gov_b.strip().lower() else 28.0
