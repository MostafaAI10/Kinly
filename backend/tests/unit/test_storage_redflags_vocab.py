"""Unit tests for verification image magic-byte validation, red-flag detector, and vocabularies."""

from __future__ import annotations

import pytest

from app.core.exceptions import AppError
from app.core.storage import validate_verification_image
from app.core.vocabularies import EGYPT_AREAS, compute_area_distance_km, resolve_area_metadata
from app.services.red_flag_service import detect_visit_red_flags


def test_image_validation_accepts_png_jpeg_webp() -> None:
    png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    mime, ext, digest = validate_verification_image(png_bytes, max_bytes=1024 * 1024)
    assert mime == "image/png"
    assert ext == "png"
    assert len(digest) == 64

    jpg_bytes = b"\xff\xd8\xff\xe0" + b"\x00" * 32
    mime, ext, _ = validate_verification_image(jpg_bytes, max_bytes=1024 * 1024)
    assert mime == "image/jpeg"
    assert ext == "jpg"

    webp_bytes = b"RIFF\x24\x00\x00\x00WEBP" + b"\x00" * 16
    mime, ext, _ = validate_verification_image(webp_bytes, max_bytes=1024 * 1024)
    assert mime == "image/webp"
    assert ext == "webp"


def test_image_validation_rejects_svg_exe_empty_and_oversized() -> None:
    with pytest.raises(AppError) as exc_empty:
        validate_verification_image(b"", max_bytes=1024)
    assert exc_empty.value.status_code == 400

    with pytest.raises(AppError) as exc_big:
        validate_verification_image(b"\x89PNG\r\n\x1a\n" + b"a" * 2048, max_bytes=1024)
    assert exc_big.value.status_code == 413

    with pytest.raises(AppError) as exc_svg:
        validate_verification_image(b"<svg><script>alert(1)</script></svg>", max_bytes=1024)
    assert exc_svg.value.status_code == 415

    with pytest.raises(AppError) as exc_exe:
        validate_verification_image(b"MZ\x90\x00executable", max_bytes=1024)
    assert exc_exe.value.status_code == 415


def test_red_flag_detector_en_ar_and_negation() -> None:
    flags, urgency = detect_visit_red_flags(
        "Required some support when moving. No fall was reported in this note."
    )
    assert "fall_reported" not in flags
    assert urgency == "none"

    flags_ar, urgency_ar = detect_visit_red_flags(
        "سقط المريض أثناء الذهاب للحمام وحدث ارتباك مفاجئ، ورفض الدواء المسائي.",
        vitals={"spo2_pct": 89, "temperature_c": 39.0},
    )
    assert "fall_reported" in flags_ar
    assert "confusion_or_disorientation" in flags_ar
    assert "missed_medication" in flags_ar
    assert "low_recorded_spo2" in flags_ar
    assert "elevated_recorded_temperature" in flags_ar
    assert urgency_ar == "high"


def test_vocabularies_match_datasets_branch() -> None:
    assert len(EGYPT_AREAS) == 25
    area, gov, tier = resolve_area_metadata("nasr city")
    assert (area, gov, tier) == ("Nasr City", "Cairo", "A")
    assert compute_area_distance_km("Nasr City", "Cairo", "Nasr City", "Cairo") == 1.5
    same_gov = compute_area_distance_km("Nasr City", "Cairo", "Heliopolis", "Cairo")
    diff_gov = compute_area_distance_km("Nasr City", "Cairo", "Alexandria East", "Alexandria")
    assert same_gov < diff_gov
