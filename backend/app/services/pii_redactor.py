"""Arabic & English PII Redaction / Pseudonymisation Engine (Section 6.2 & Section 11.3).

Removes or pseudonymises direct identifiers (names, Egyptian phone numbers, 14-digit
Egyptian National IDs, emails, and exact street/building/apartment addresses) BEFORE
any text is transmitted to an external LLM API.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

# Arabic-Indic & Extended Arabic-Indic digits to ASCII for reliable numeric pattern matching
_ARABIC_DIGITS_MAP = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
# Egyptian National ID: 14 digits starting with 2 or 3 (century code)
_EG_NATIONAL_ID_RE = re.compile(r"(?<!\d)[23]\d{13}(?!\d)")
# Egyptian mobile numbers (+201x, 00201x, 01[0125]xxxxxxxx) & landlines (+202 / 02-xxxxxxxx)
_EG_PHONE_RE = re.compile(
    r"(?:(?:\+|00)\s*20[\s\-]?)?(?:0?1[0125][\s\-]?\d{3,4}[\s\-]?\d{4,5}|0[2345689][\s\-]?\d{7,8})"
)
# Exact street / apartment / building addresses (English & Arabic)
_ADDRESS_EN_RE = re.compile(
    r"\b\d{1,4}\s+[A-Za-z0-9\s\-]{2,40}\b(?:Street|St\.|Road|Rd\.|Avenue|Ave\.|Building|Bldg\.|Apt\.?|Apartment|Floor|Flat)\b[^\n,.]*",
    re.IGNORECASE,
)
_ADDRESS_AR_RE = re.compile(
    r"(?:(?:شارع|ش\.|عمارة|عقار|برج|شقة|الدور|الطابق)\s+[^\n،.؛]{2,45})"
)
# Honorific name patterns (English & Arabic)
_HONORIFIC_EN_RE = re.compile(
    r"\b(?:Mr\.?|Mrs\.?|Ms\.?|Miss|Dr\.?|Nurse|Eng\.?)\s+[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}\b"
)
_HONORIFIC_AR_RE = re.compile(
    r"(?:الأستاذ|أستاذ|الأستاذة|أستاذة|الحاج|الحاجة|السيد|السيدة|الدكتور|الدكتورة|الممرض|الممرضة)\s+[\u0600-\u06FF]+(?:\s+[\u0600-\u06FF]+)?"
)


@dataclass
class RedactionResult:
    text: str
    redactions_count: int = 0
    categories: dict[str, int] = field(default_factory=dict)


def _normalize_digits(text: str) -> str:
    return text.translate(_ARABIC_DIGITS_MAP)


def redact_pii(
    text: str,
    *,
    known_names: Iterable[str] = (),
    known_phones: Iterable[str] = (),
    known_emails: Iterable[str] = (),
) -> RedactionResult:
    """Redact direct identifiers from bilingual Arabic/English text deterministically."""
    if not text:
        return RedactionResult(text="", redactions_count=0)

    working = _normalize_digits(text)
    categories: dict[str, int] = {}
    total = 0

    def _apply(pattern: re.Pattern[str], replacement: str, category: str) -> None:
        nonlocal working, total
        working, count = pattern.subn(replacement, working)
        if count:
            total += count
            categories[category] = categories.get(category, 0) + count

    # 1. Exact known direct identifiers first (longest first to prevent partial replacements)
    for email in sorted({e.strip() for e in known_emails if e and len(e.strip()) >= 5}, key=len, reverse=True):
        _apply(re.compile(re.escape(email), re.IGNORECASE), "[REDACTED_EMAIL]", "email")

    for phone in sorted({p.strip() for p in known_phones if p and len(p.strip()) >= 7}, key=len, reverse=True):
        norm_phone = _normalize_digits(phone)
        _apply(re.compile(re.escape(norm_phone)), "[REDACTED_PHONE]", "phone")

    for name in sorted({n.strip() for n in known_names if n and len(n.strip()) >= 3}, key=len, reverse=True):
        # Skip pseudonymous placeholders like PAT-0001
        if re.fullmatch(r"PAT-\d+", name):
            continue
        _apply(re.compile(re.escape(name), re.IGNORECASE), "[PATIENT_OR_PERSON]", "known_name")

    # 2. Structured PII patterns
    _apply(_EMAIL_RE, "[REDACTED_EMAIL]", "email")
    _apply(_EG_NATIONAL_ID_RE, "[REDACTED_NATIONAL_ID]", "national_id")
    _apply(_EG_PHONE_RE, "[REDACTED_PHONE]", "phone")
    _apply(_ADDRESS_EN_RE, "[REDACTED_ADDRESS]", "address")
    _apply(_ADDRESS_AR_RE, "[عنوان محذوف]", "address")
    _apply(_HONORIFIC_EN_RE, "[PERSON_NAME]", "person_name")
    _apply(_HONORIFIC_AR_RE, "[اسم شخص]", "person_name")

    return RedactionResult(text=working, redactions_count=total, categories=categories)
