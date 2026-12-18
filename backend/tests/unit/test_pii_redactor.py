"""Unit tests for Arabic & English PII Redaction before external LLM transmission (Section 6.2 & 11.3)."""

from __future__ import annotations

from app.services.pii_redactor import redact_pii


def test_redacts_egyptian_phones_national_id_emails_and_addresses_en() -> None:
    raw = (
        "Visited Mr. Mahmoud Hassan at 45 Abbas El-Akkad Street Apt 12. "
        "Family phone +201012345678 and backup 012-3456-7890. "
        "National ID 25003150104567. Email mahmoud.family@example.com. "
        "Patient walked 10 minutes without dizziness."
    )
    result = redact_pii(
        raw,
        known_names=["Mahmoud Hassan"],
        known_phones=["+201012345678"],
        known_emails=["mahmoud.family@example.com"],
    )
    assert "Mahmoud Hassan" not in result.text
    assert "+201012345678" not in result.text
    assert "012-3456-7890" not in result.text
    assert "25003150104567" not in result.text
    assert "mahmoud.family@example.com" not in result.text
    assert "Abbas El-Akkad" not in result.text
    # Clinical observation preserved!
    assert "walked 10 minutes without dizziness" in result.text
    assert result.redactions_count >= 5


def test_redacts_arabic_pii_and_arabic_indic_digits() -> None:
    raw = (
        "تمت زيارة الحاج مصطفى محمود في شارع النصر عمارة ١٤ شقة ٥. "
        "رقم هاتف الأسرة ٠١٠٠٩٨٧٦٥٤٣ والرقم القومي ٢٤٨٠٥١٢٠١٠١٢٣٤. "
        "تناول المريض وجبة الإفطار بشكل معتاد."
    )
    result = redact_pii(raw, known_names=["مصطفى محمود"])
    assert "مصطفى محمود" not in result.text
    assert "01009876543" not in result.text
    assert "24805120101234" not in result.text
    assert "شارع النصر" not in result.text
    assert "تناول المريض وجبة الإفطار بشكل معتاد" in result.text
    assert result.redactions_count >= 3


def test_preserves_synthetic_pseudonym_pat_id() -> None:
    raw = "PAT-0001 completed morning mobility exercises."
    result = redact_pii(raw, known_names=["PAT-0001"])
    assert "PAT-0001" in result.text
    assert result.redactions_count == 0
