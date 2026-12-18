"""Non-diagnostic bilingual red-flag awareness detector for visit notes (Section 5.3 stretch).

Strictly keyword/rule based to surface notable documented events (falls, missed medications,
confusion, breathing distress, chest pain, severe fever) for human follow-up. Never diagnoses.
"""

from __future__ import annotations

import re

# (flag_code, urgency, regex_pattern)
_RED_FLAG_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "chest_pain_reported",
        "high",
        re.compile(r"\b(chest\s+pain|ألم\s*(شديد\s*)?(في\s*)?الصدر|وجع\s*في\s*الصدر)\b", re.IGNORECASE),
    ),
    (
        "breathing_difficulty",
        "high",
        re.compile(
            r"(shortness\s+of\s+breath|difficulty\s+breathing|ضيق\s*(في\s*)?التنفس|صعوبة\s*(في\s*)?التنفس)",
            re.IGNORECASE,
        ),
    ),
    (
        "fall_reported",
        "high",
        re.compile(
            r"(?<!no\s)(?<!لم\sيتم\sالإبلاغ\sعن\s)(?<!دون\s)(?<!بدون\s)\b(fell|fall\s+occurred|patient\s+fell|سقط\s*المريض|وقع\s*المريض|حادث\s*سقوط)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "confusion_or_disorientation",
        "medium",
        re.compile(
            r"(sudden\s+confusion|disoriented|delirium|ارتباك\s*(مفاجئ|شديد)?|تشوش\s*(ذهني)?|هذيان)",
            re.IGNORECASE,
        ),
    ),
    (
        "missed_medication",
        "medium",
        re.compile(
            r"(missed\s+(a\s+)?(dose|medication)|refused\s+medication|لم\s*يتناول\s*الدواء|فوّت\s*الجرعة|رفض\s*الدواء|نسيان\s*الدواء)",
            re.IGNORECASE,
        ),
    ),
    (
        "elevated_fever_or_pain",
        "low",
        re.compile(
            r"(high\s+fever|severe\s+pain|حرارة\s*مرتفعة|سخونية\s*شديدة|ألم\s*شديد)",
            re.IGNORECASE,
        ),
    ),
)

_URGENCY_ORDER = {"none": 0, "low": 1, "medium": 2, "high": 3}


def detect_visit_red_flags(free_text: str, vitals: dict | None = None) -> tuple[list[str], str]:
    """Inspect a visit note and optional vitals for non-diagnostic awareness flags."""
    flags: list[str] = []
    highest = "none"

    for code, urgency, pattern in _RED_FLAG_RULES:
        if pattern.search(free_text):
            flags.append(code)
            if _URGENCY_ORDER[urgency] > _URGENCY_ORDER[highest]:
                highest = urgency

    if vitals:
        spo2 = vitals.get("spo2_pct")
        if isinstance(spo2, int | float) and spo2 < 92:
            flags.append("low_recorded_spo2")
            if _URGENCY_ORDER["high"] > _URGENCY_ORDER[highest]:
                highest = "high"

        temp = vitals.get("temperature_c")
        if isinstance(temp, int | float) and temp >= 38.5:
            flags.append("elevated_recorded_temperature")
            if _URGENCY_ORDER["medium"] > _URGENCY_ORDER[highest]:
                highest = "medium"

        systolic = vitals.get("systolic_bp")
        if isinstance(systolic, int | float) and (systolic >= 180 or systolic <= 85):
            flags.append("notable_recorded_blood_pressure")
            if _URGENCY_ORDER["high"] > _URGENCY_ORDER[highest]:
                highest = "high"

    return sorted(set(flags)), highest
