"""Unit tests for Handoff Summary schema validation and source-ID hallucination rejection (Section 6.2)."""

from __future__ import annotations

from app.services.ml_handoff_service import validate_and_ground_handoff_payload


def test_valid_handoff_passes_with_full_source_rate() -> None:
    raw = {
        "current_status": [{"text": "Patient rested calmly.", "source_note_ids": ["VN00001"]}],
        "medication_changes": [{"text": "Evening dose reminded.", "source_note_ids": ["VN00002"]}],
        "watch_items": [{"text": "Interrupted sleep noted.", "source_note_ids": ["VN00002"]}],
        "changes_since_last_visit": [{"text": "Status changed to needs_follow_up.", "source_note_ids": ["VN00001", "VN00002"]}],
        "open_questions": [{"text": "not recorded", "source_note_ids": []}],
        "sources": ["VN00001", "VN00002"],
    }
    sections, sources, rate, had_err = validate_and_ground_handoff_payload(
        raw,
        allowed_note_ids={"VN00001", "VN00002"},
        language="en",
    )
    assert had_err is False
    assert rate == 1.0
    assert sources == ["VN00001", "VN00002"]
    assert sections["open_questions"][0].text == "not recorded"


def test_rejects_hallucinated_note_ids_and_fills_missing_with_not_recorded_ar() -> None:
    raw = {
        "current_status": [
            {"text": "Valid observation", "source_note_ids": ["VN00001"]},
            {"text": "Fabricated claim citing fake note", "source_note_ids": ["VN99999"]},
        ],
        "medication_changes": [],
        "watch_items": [{"text": "Fake watch item", "source_note_ids": ["UNKNOWN_ID"]}],
        "changes_since_last_visit": None,
        "open_questions": [],
        "sources": ["VN00001", "VN99999"],
    }
    sections, sources, rate, had_err = validate_and_ground_handoff_payload(
        raw,
        allowed_note_ids={"VN00001"},
        language="ar",
    )
    assert had_err is True
    assert sources == ["VN00001"]
    assert len(sections["current_status"]) == 1
    assert sections["current_status"][0].text == "Valid observation"
    # Empty/stripped sections MUST be filled with Arabic "غير مسجل"
    assert sections["medication_changes"][0].text == "غير مسجل"
    assert sections["watch_items"][0].text == "غير مسجل"
    assert sections["changes_since_last_visit"][0].text == "غير مسجل"
    assert rate == 1.0
