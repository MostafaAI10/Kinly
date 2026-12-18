"""Bilingual (Arabic/English) messaging, disclaimers, and localization helpers."""

from __future__ import annotations

from typing import Literal

Language = Literal["ar", "en"]

HANDOFF_DISCLAIMER: dict[Language, str] = {
    "en": (
        "Decision-support summary grounded strictly in recorded Kinly visit notes. "
        "It does NOT constitute medical advice, diagnosis, or treatment, and supports "
        "rather than replaces a direct caregiver handover."
    ),
    "ar": (
        "ملخص دعم قرار يستند فقط إلى ملاحظات الزيارات المسجلة في كينلي. "
        "لا يُعد هذا الملخص نصيحة طبية أو تشخيصًا أو علاجًا، وهو يدعم التسليم المباشر "
        "بين مقدمي الرعاية ولا يحل محله."
    ),
}

FEE_DISCLAIMER: dict[Language, str] = {
    "en": (
        "Synthetic MVP guidance range in EGP, not a binding price. "
        "Final rates are agreed directly between the family and caregiver."
    ),
    "ar": (
        "نطاق إرشادي اصطناعي بالجنيه المصري وليس سعرًا ملزمًا. "
        "يتم الاتفاق على الأجر النهائي مباشرة بين الأسرة ومقدم الرعاية."
    ),
}

MATCHING_DISCLAIMER: dict[Language, str] = {
    "en": (
        "AI/ML ranking suggestions are decision support only (trained/evaluated on synthetic MVP data). "
        "Families make the final selection."
    ),
    "ar": (
        "ترتيب مقدمي الرعاية هو أداة لدعم القرار فقط (مبني على بيانات اصطناعية للنموذج الأولي). "
        "القرار النهائي يعود دائمًا للأسرة."
    ),
}

RED_FLAG_DISCLAIMER: dict[Language, str] = {
    "en": (
        "Automated keyword highlight for caregiver/family awareness only — not a medical assessment. "
        "Contact qualified medical services immediately in any emergency."
    ),
    "ar": (
        "تنبيه آلي بالكلمات المفتاحية للتوعية فقط وليس تقييمًا طبيًا. "
        "يُرجى التواصل مع الخدمات الطبية المختصة فورًا في أي حالة طارئة."
    ),
}

NOT_RECORDED_TOKEN: dict[Language, str] = {
    "en": "not recorded",
    "ar": "غير مسجل",
}


def resolve_language(accept_language: str | None, fallback: Language = "ar") -> Language:
    """Resolve 'ar' or 'en' from an Accept-Language header or explicit parameter."""
    if not accept_language:
        return fallback
    lowered = accept_language.lower().strip()
    if lowered.startswith("en"):
        return "en"
    if lowered.startswith("ar"):
        return "ar"
    return fallback
