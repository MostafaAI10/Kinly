"""Orchestration, privacy filtering, and evidence-reference validation."""

from __future__ import annotations

import re
import logging
from dataclasses import dataclass
from collections.abc import Callable

from .data import CareContext, HandoffRepository
from .provider import (
    ProviderError,
    ProviderOutputError,
    ProviderRequestError,
    ProviderUnavailableError,
    SummaryProvider,
)
from .schemas import (
    HandoffClaim,
    HandoffSummary,
    NOT_RECORDED_AR,
    NOT_RECORDED_EN,
    TranslationItem,
    TranslationResponse,
)

logger = logging.getLogger(__name__)

_EMAIL = re.compile(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b")
_PHONE = re.compile(r"(?<!\w)(?:\+?\d[\d\s().-]{7,}\d)(?!\w)")
_ADDRESS = re.compile(
    r"(?im)(?:\baddress\b|العنوان)\s*[:：]\s*[^\n,;]+|"
    r"\b\d{1,5}\s+[A-Za-z][\w .'-]{1,50}\s+(?:street|st\.?|road|rd\.?|avenue|ave\.?)\b|"
    r"(?:شارع|طريق|ميدان)\s+[^،,؛;\n]+"
)
_LABELED_NAME = re.compile(
    r"(?im)(?:\b(?:patient\s+name|caregiver\s+name|full\s+name|name)\b|"
    r"اسم\s+(?:المريض|المريضة|مقدم\s+الرعاية|مقدمة\s+الرعاية)|الاسم)"
    r"\s*(?:is\s+|[:：=-]\s*)[^\n,;،]+"
)
_TITLED_NAME = re.compile(
    r"(?i)\b(?:mr|mrs|ms|miss|dr|doctor)\.?\s+[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)?"
)
_ARABIC_TITLED_NAME = re.compile(
    r"(?:السيد|السيدة|الأستاذ|الأستاذة|الدكتور|الدكتورة)\s+"
    r"[\u0621-\u064A]+(?:\s+[\u0621-\u064A]+){0,2}"
)
_INTAKE_CLAIM = re.compile(r"(?i)\b(?:administered|given|taken|took|intake)\b|تناول|أخذ|اعطي|أعطي|تم\s+إعطاء")
_INTAKE_NEGATION = re.compile(
    r"(?i)\b(?:not\s+(?:given|taken|administered|verified|recorded|confirmed)|"
    r"never\s+administered|not_recorded)\b|"
    r"لم\s+(?:يتم\s+)?(?:إعطاء|اعطاء|تناول|أخذ|يتناول|يأخذ|يعطي)|"
    r"ما\s*(?:اخدش|أخدش|تناولش|اداش)|غير\s+مسجل"
)
_ARABIC_INTAKE_NEGATION = re.compile(
    r"\u0644\u0645\s+(?:\u064A\u062A\u0645\s+)?"
    r"(?:\u0627\u0644\u062A\u062D\u0642\u0642|\u062A\u0633\u062C\u064A\u0644|"
    r"\u062A\u0623\u0643\u064A\u062F|\u0625\u0639\u0637\u0627\u0621|\u062A\u0646\u0627\u0648\u0644)|"
    r"\u063A\u064A\u0631\s+(?:\u0645\u0633\u062C\u0644|\u0645\u0624\u0643\u062F|\u0645\u062A\u062D\u0642\u0642)"
)
_ARABIC_INTAKE_UNVERIFIED = re.compile(
    r"\u0644\u0645\s+(?:\u064A\u062A\u0645\s+)?"
    r"(?:\u0627\u0644\u062A\u0623\u0643\u062F|\u0627\u0644\u062A\u062D\u0642\u0642|\u062A\u0633\u062C\u064A\u0644)\s+"
    r"\u0645\u0646\s+(?:\u062A\u0646\u0627\u0648\u0644\u0647\u0645?\u0627?|"
    r"\u0623\u062E\u0630\u0647\u0645?\u0627?)"
)
_MEDICATION_SUBJECT = re.compile(r"(?i)\b(?:medication|medicine|drug|dose)\b|دواء|الدواء|جرعة|الجرعة")
_VITAL_TERM = re.compile(r"(?i)\b(?:vital|blood pressure|pulse|glucose|sugar|temperature)\b|ضغط|نبض|سكر|حرارة")
_VITAL_INTERPRETATION = re.compile(r"(?i)\b(?:high|low|normal|abnormal|elevated|critical)\b|مرتفع|منخفض|طبيعي|غير طبيعي|حرج")
_MEDICAL_ADVICE = re.compile(r"(?i)\b(?:should|recommend|increase|decrease|take|consult)\b|يجب|أنصح|راجع الطبيب|زود|قلل")


class UnknownCareFileError(LookupError):
    """Raised when no care file matches the requested ID."""


class InvalidEvidenceError(ProviderError):
    """Raised when a model cites a note not present in the supplied evidence."""


def redact_text(value: str) -> str:
    """Redact common English/Arabic direct identifiers before an external model call."""
    value = _EMAIL.sub("[REDACTED_EMAIL]", value)
    value = _PHONE.sub("[REDACTED_PHONE]", value)
    value = _ADDRESS.sub("[REDACTED_ADDRESS]", value)
    value = _LABELED_NAME.sub("[REDACTED_NAME]", value)
    value = _TITLED_NAME.sub("[REDACTED_NAME]", value)
    return _ARABIC_TITLED_NAME.sub("[REDACTED_NAME]", value)


def build_prompt_context(context: CareContext) -> dict:
    """Keep only fields needed for handoff; omit pseudonym and precise location."""
    profile = context.care_file
    return {
        "care_profile": {
            "age_band": profile.get("age_band", "not recorded"),
            "condition_categories": profile.get("condition_categories", "not recorded"),
            "mobility_level": profile.get("mobility_level", "not recorded"),
            "preferred_language": profile.get("preferred_language", "not recorded"),
            "care_complexity": profile.get("care_complexity", "not recorded"),
        },
        "medications": [
            {
                "medication_record_id": row.get("medication_record_id", ""),
                "medication_label": row.get("medication_label", ""),
                "dose_text": redact_text(row.get("dose_text", "")),
                "schedule_text": redact_text(row.get("schedule_text", "")),
                "status": row.get("status", ""),
                "effective_date": row.get("effective_date", ""),
                "source_note_id": row.get("source_note_id", ""),
            }
            for row in context.medications
            if row.get("status", "").strip().casefold() in {"changed", "discontinued"}
        ],
        "visit_notes": [
            {
                "visit_note_id": row.get("visit_note_id", ""),
                "visit_date": row.get("visit_date", ""),
                "event_type": row.get("event_type", ""),
                "status_tag": row.get("status_tag", ""),
                "language": row.get("language", ""),
                "note_text": redact_text(row.get("note_text", "")),
                "tasks_completed": redact_text(row.get("tasks_completed", "")),
                "medication_administered": redact_text(row.get("medication_administered", "")),
                "vitals_recorded": row.get("vitals_recorded", ""),
            }
            for row in context.notes
        ],
    }


def _is_not_recorded(text: str) -> bool:
    return text.strip().casefold() in {NOT_RECORDED_EN, NOT_RECORDED_AR, "غير مسجلة"}


_ARABIC_LETTERS = re.compile(r"[\u0621-\u064A\u066E-\u06D3\u06FA-\u06FC]")
_LATIN_LETTERS = re.compile(r"[A-Za-z]")
_NUMBER_TOKEN = re.compile(r"(?<![\w])\d+(?:[.,:/-]\d+)*(?![\w])")
_DIGIT_TRANSLATION = str.maketrans(
    "\u0660\u0661\u0662\u0663\u0664\u0665\u0666\u0667\u0668\u0669"
    "\u06F0\u06F1\u06F2\u06F3\u06F4\u06F5\u06F6\u06F7\u06F8\u06F9",
    "01234567890123456789",
)
_ARABIC_DOSE_WORDS = re.compile(
    r"(?<!\w)(?:\u0642\u0631\u0635\s+\u0648\u0627\u062D\u062F|"
    r"\u0642\u0631\u0635\u064B\u0627\s+\u0648\u0627\u062D\u062F\u064B\u0627|"
    r"\u0642\u0631\u0635\u064A\u0646|\u0642\u0631\u0635\u0627\u0646)(?!\w)"
)
_ENGLISH_TABLET_COUNT = re.compile(r"(?i)(?<!\w)([12]|one|two)\s+tablets?(?!\w)")
_COMPARISON_FIELDS = (
    "status_tag",
    "note_text",
    "tasks_completed",
    "medication_administered",
    "vitals_recorded",
)
_EXPLICIT_CHANGE = re.compile(
    r"(?i)\b(?:changed|change|improved|worsened|better than (?:the )?previous|"
    r"worse than (?:the )?previous)\b|تغير|اتغير|تحسن|أفضل من السابق|أسوأ من السابق"
)
_EXPLICIT_NO_CHANGE = re.compile(
    r"(?i)\b(?:no change|unchanged|same as (?:the )?previous)\b|مفيش تغيير|مافيش تغيير|لا يوجد تغيير|لا تغيير"
)


@dataclass(frozen=True, slots=True)
class BuiltHandoffItem:
    item_id: str
    section: str
    text: str
    source_note_ids: tuple[str, ...]
    date: str | None = None
    medication_names: tuple[str, ...] = ()
    fallback_text: str | None = None


def _without_terms(text: str, terms: set[str]) -> str:
    for term in sorted(terms, key=len, reverse=True):
        if term:
            exact_label = rf"(?<!\w){re.escape(term)}(?!\w)"
            text = re.sub(exact_label, " ", text, flags=re.IGNORECASE)
    return text


def _latest_by_event_type(notes: list[dict[str, str]]) -> dict[str, dict[str, str]]:
    latest: dict[str, dict[str, str]] = {}
    ordered = sorted(notes, key=lambda row: (row.get("visit_date", ""), row.get("visit_note_id", "")))
    for note in ordered:
        latest[note.get("event_type", "").strip().casefold()] = note
    return latest


def _changed_note_pairs(window_notes: list[dict[str, str]]) -> set[tuple[str, str]]:
    """Return (latest-date note, earlier note) pairs with comparable recorded changes."""
    if not window_notes:
        return set()
    latest_date = max(note.get("visit_date", "") for note in window_notes)
    latest_notes = [note for note in window_notes if note.get("visit_date", "") == latest_date]
    pairs: set[tuple[str, str]] = set()
    for latest in latest_notes:
        event_type = latest.get("event_type", "").casefold()
        earlier_same_type = [
            note
            for note in window_notes
            if note.get("event_type", "").casefold() == event_type
            and note.get("visit_date", "") < latest_date
        ]
        if not earlier_same_type:
            continue
        earlier = max(
            earlier_same_type,
            key=lambda note: (note.get("visit_date", ""), note.get("visit_note_id", "")),
        )
        if any(
            latest.get(field, "").strip().casefold() != earlier.get(field, "").strip().casefold()
            for field in _COMPARISON_FIELDS
        ):
            pairs.add((latest["visit_note_id"], earlier["visit_note_id"]))
    return pairs


def _explicit_change_pairs(window_notes: list[dict[str, str]]) -> list[tuple[dict[str, str], dict[str, str]]]:
    """Select latest-date notes that explicitly record a change versus a prior same-type note."""
    if not window_notes:
        return []
    latest_date = max(note.get("visit_date", "") for note in window_notes)
    pairs: list[tuple[dict[str, str], dict[str, str]]] = []
    for latest in sorted(
        (note for note in window_notes if note.get("visit_date", "") == latest_date),
        key=lambda row: (row.get("event_type", ""), row.get("visit_note_id", "")),
    ):
        event_type = latest.get("event_type", "").casefold()
        earlier = [
            note
            for note in window_notes
            if note.get("event_type", "").casefold() == event_type
            and note.get("visit_date", "") < latest_date
        ]
        text = latest.get("note_text", "")
        explicit = not _EXPLICIT_NO_CHANGE.search(text) and (
            latest.get("status_tag", "").casefold() == "improved"
            or bool(_EXPLICIT_CHANGE.search(text))
        )
        if explicit and earlier:
            previous = max(
                earlier,
                key=lambda row: (row.get("visit_date", ""), row.get("visit_note_id", "")),
            )
            pairs.append((previous, latest))
    return pairs


def build_handoff_items(context: CareContext, language: str) -> list[BuiltHandoffItem]:
    """Build section membership and evidence IDs in Python before translation."""
    note_by_id = {note["visit_note_id"]: note for note in context.notes}
    window_ids = set(context.window_note_ids) or set(note_by_id)
    window_notes = [note_by_id[note_id] for note_id in window_ids if note_id in note_by_id]
    latest_by_event = _latest_by_event_type(window_notes)
    medication_names = tuple(
        dict.fromkeys(
            medication.get("medication_label", "").strip()
            for medication in context.medications
            if medication.get("medication_label", "").strip()
        )
    )
    items: list[BuiltHandoffItem] = []

    def add(
        section: str,
        text: str,
        note_ids: tuple[str, ...],
        names: tuple[str, ...] = (),
        fallback_text: str | None = None,
    ) -> None:
        item_id = f"item-{len(items) + 1:04d}"
        item_date = max(
            (note_by_id[note_id].get("visit_date", "") for note_id in note_ids if note_id in note_by_id),
            default=None,
        ) or None
        items.append(BuiltHandoffItem(item_id, section, text, note_ids, item_date, names, fallback_text))

    def note_text(note: dict[str, str]) -> str:
        text = note.get("note_text", "").strip()
        if not text:
            tasks = note.get("tasks_completed", "").strip()
            text = tasks or f"No text was recorded for the {note.get('event_type', 'visit')} event."
        return redact_text(text)

    for note in sorted(
        latest_by_event.values(), key=lambda row: (row.get("visit_date", ""), row.get("event_type", ""))
    ):
        add("current_status", note_text(note), (note["visit_note_id"],), medication_names)

    for note in sorted(
        latest_by_event.values(), key=lambda row: (row.get("visit_date", ""), row.get("visit_note_id", ""))
    ):
        if note.get("status_tag", "").strip().casefold() == "needs_follow_up":
            text = note_text(note)
            add("watch_items", text, (note["visit_note_id"],), medication_names)
            add("open_questions", text, (note["visit_note_id"],), medication_names)

    for medication in sorted(
        context.medications,
        key=lambda row: (row.get("effective_date", ""), row.get("medication_record_id", "")),
    ):
        if medication.get("status", "").strip().casefold() not in {"changed", "discontinued"}:
            continue
        source_id = medication.get("source_note_id", "")
        note = note_by_id.get(source_id)
        label = medication.get("medication_label", "").strip()
        if not note or not label or label.casefold() not in note.get("note_text", "").casefold():
            continue
        status = medication.get("status", "").strip()
        original_note_text = note_text(note)
        text = f"Medication record status is {status}. Note: {original_note_text}"
        add("medication_changes", text, (source_id,), (label,), original_note_text)

    for previous, latest in _explicit_change_pairs(window_notes):
        text = f"Previous record: {note_text(previous)} Latest record: {note_text(latest)}"
        add(
            "changes_since_last_visit",
            text,
            (previous["visit_note_id"], latest["visit_note_id"]),
            medication_names,
            note_text(latest),
        )

    placeholder = NOT_RECORDED_EN if language == "en" else NOT_RECORDED_AR
    for section in (
        "current_status",
        "medication_changes",
        "watch_items",
        "changes_since_last_visit",
        "open_questions",
    ):
        if not any(item.section == section for item in items):
            add(section, placeholder, (), ())
    return items


def _translation_failure(item: BuiltHandoffItem, text: str, language: str) -> str | None:
    translated = text.strip()
    if not translated:
        return "empty_text"
    if _language_failure(item, translated, language):
        return "language"
    if _normalized_number_tokens(item.text) != _normalized_number_tokens(translated):
        return "numbers"
    for medication_name in item.medication_names:
        expected = len(re.findall(re.escape(medication_name), item.text, flags=re.IGNORECASE))
        actual_matches = re.findall(re.escape(medication_name), translated, flags=re.IGNORECASE)
        if len(actual_matches) != expected or any(match != medication_name for match in actual_matches):
            return "medication_name"
    if _MEDICAL_ADVICE.search(translated):
        return "medical_advice"
    if _VITAL_TERM.search(translated) and _VITAL_INTERPRETATION.search(translated):
        return "vital_interpretation"
    output_claims_intake = bool(_INTAKE_CLAIM.search(translated)) and (
        bool(_MEDICATION_SUBJECT.search(translated))
        or any(label.casefold() in translated.casefold() for label in item.medication_names)
    )
    source_records_intake = bool(_INTAKE_CLAIM.search(item.text)) and (
        bool(_MEDICATION_SUBJECT.search(item.text))
        or any(label.casefold() in item.text.casefold() for label in item.medication_names)
    )
    if output_claims_intake and not _intake_is_negated(translated) and (
        not source_records_intake or _intake_is_negated(item.text)
    ):
        return "unrecorded_medication_intake"
    return None


def _language_failure(item: BuiltHandoffItem, text: str, language: str) -> bool:
    language_text = _without_terms(text, set(item.medication_names))
    has_arabic_letters = any(
        "\u0621" <= character <= "\u064A"
        or "\u066E" <= character <= "\u06D3"
        or "\u06FA" <= character <= "\u06FC"
        for character in language_text
    )
    has_latin_letters = any(character.isascii() and character.isalpha() for character in language_text)
    if language == "ar":
        return has_latin_letters
    if language == "en":
        return has_arabic_letters
    return True


def _intake_is_negated(text: str) -> bool:
    return bool(
        _INTAKE_NEGATION.search(text)
        or _ARABIC_INTAKE_NEGATION.search(text)
        or _ARABIC_INTAKE_UNVERIFIED.search(text)
    )


def is_in_requested_language(item: BuiltHandoffItem, language: str) -> bool:
    """Return true when source text needs no cross-language translation."""
    return bool(item.text.strip()) and not _language_failure(item, item.text, language)


def _normalized_number_tokens(text: str) -> list[str]:
    """Normalize Arabic/English one- and two-tablet phrasing before number checks."""
    normalized = text.translate(_DIGIT_TRANSLATION)

    def arabic_dose(match: re.Match[str]) -> str:
        two_tablets = {"\u0642\u0631\u0635\u064A\u0646", "\u0642\u0631\u0635\u0627\u0646"}
        return "2" if match.group(0) in two_tablets else "1"

    normalized = _ARABIC_DOSE_WORDS.sub(arabic_dose, normalized)
    normalized = _ENGLISH_TABLET_COUNT.sub(
        lambda match: "1" if match.group(1).casefold() in {"1", "one"} else "2",
        normalized,
    )
    return _NUMBER_TOKEN.findall(normalized)


def _get_translations(
    provider: SummaryProvider,
    items: list[BuiltHandoffItem],
    language: str,
) -> tuple[dict[str, str], dict[str, str], str | None, bool]:
    """Return accepted translations and per-item failure checks without exposing evidence IDs."""
    try:
        request_items = [TranslationItem(item_id=item.item_id, text=item.text) for item in items]
        response = provider.translate(request_items, language)
    except ProviderRequestError:
        raise
    except Exception as error:
        check = f"provider_{type(error).__name__}"
        for item in items:
            logger.warning("translation validation failed check=%s item_id=%s", check, item.item_id)
        return (
            {},
            {item.item_id: check for item in items},
            getattr(provider, "last_used_model", None),
            bool(getattr(provider, "last_degraded", False)),
        )

    expected_ids = {item.item_id for item in items}
    grouped: dict[str, list[str]] = {}
    for translated_item in response.items:
        if translated_item.item_id not in expected_ids:
            logger.warning("translation validation failed check=unexpected_item_id item_id=unmatched")
            continue
        grouped.setdefault(translated_item.item_id, []).append(translated_item.text)

    accepted: dict[str, str] = {}
    failures: dict[str, str] = {}
    for item in items:
        values = grouped.get(item.item_id, [])
        check = "missing_item" if not values else "duplicate_item" if len(values) != 1 else None
        translated_text = values[0] if len(values) == 1 else ""
        if check is None:
            check = _translation_failure(item, translated_text, language)
        if check is None:
            accepted[item.item_id] = translated_text.strip()
        else:
            logger.warning("translation validation failed check=%s item_id=%s", check, item.item_id)
            failures[item.item_id] = check
    return (
        accepted,
        failures,
        getattr(provider, "last_used_model", None),
        bool(getattr(provider, "last_degraded", False)),
    )


def validate_evidence(
    summary: HandoffSummary,
    context: CareContext,
    language: str,
) -> HandoffSummary:
    """Reject cross-file/unknown references and unsafe or unsupported claim types."""
    placeholder = NOT_RECORDED_EN if language == "en" else NOT_RECORDED_AR
    note_by_id = {note["visit_note_id"]: note for note in context.notes}
    allowed_note_ids = set(note_by_id)
    medication_labels = {
        medication.get("medication_label", "").strip().casefold()
        for medication in context.medications
        if medication.get("medication_label", "").strip()
    }
    exact_medication_labels = {
        medication.get("medication_label", "").strip()
        for medication in context.medications
        if medication.get("medication_label", "").strip()
    }
    window_ids = set(context.window_note_ids) or set(note_by_id)
    window_notes = [note_by_id[note_id] for note_id in window_ids if note_id in note_by_id]
    latest_by_event = _latest_by_event_type(window_notes)
    latest_event_ids = {note["visit_note_id"] for note in latest_by_event.values()}
    changed_pairs = _changed_note_pairs(window_notes)
    eligible_medications = [
        medication
        for medication in context.medications
        if medication.get("status", "").strip().casefold() in {"changed", "discontinued"}
    ]
    normalized = summary.model_dump()
    for section_name in HandoffSummary.model_fields:
        if section_name == "notice":
            continue
        claims = normalized[section_name]
        if section_name == "changes_since_last_visit" and not changed_pairs:
            normalized[section_name] = [{"text": placeholder, "source_note_ids": []}]
            continue
        if not claims:
            if section_name == "changes_since_last_visit" and changed_pairs:
                raise InvalidEvidenceError(
                    "Recorded differences require a changes_since_last_visit comparison"
                )
            normalized[section_name] = [{"text": placeholder, "source_note_ids": []}]
            continue
        for claim in claims:
            claim_text = claim["text"]
            source_note_ids = claim["source_note_ids"]
            if _is_not_recorded(claim_text):
                if section_name == "changes_since_last_visit" and changed_pairs:
                    raise InvalidEvidenceError(
                        "A change was recorded; changes_since_last_visit cannot be not recorded"
                    )
                claim["text"] = placeholder
                claim["source_note_ids"] = []
                continue
            if not source_note_ids:
                raise InvalidEvidenceError(f"Claim in {section_name} has no source note citation")
            unknown_ids = set(source_note_ids) - allowed_note_ids
            if unknown_ids:
                raise InvalidEvidenceError(
                    f"Claim in {section_name} cites unknown note IDs: {sorted(unknown_ids)}"
                )
            cited_notes = [note_by_id[note_id] for note_id in source_note_ids]
            language_checked_text = _without_terms(claim_text, exact_medication_labels)
            if (language == "en" and _ARABIC_LETTERS.search(language_checked_text)) or (
                language == "ar" and _LATIN_LETTERS.search(language_checked_text)
            ):
                raise InvalidEvidenceError(f"Claim in {section_name} is not in the requested language")
            for label in exact_medication_labels:
                if re.search(re.escape(label), claim_text, flags=re.IGNORECASE) and label not in claim_text:
                    raise InvalidEvidenceError("Medication names must preserve their recorded spelling")
            cited_record_text = "\n".join(
                " ".join(note.get(field, "") for field in (*_COMPARISON_FIELDS, "visit_date"))
                for note in cited_notes
            )
            cited_record_text += "\n" + "\n".join(
                " ".join(str(value) for value in medication.values())
                for medication in context.medications
                if medication.get("source_note_id", "") in source_note_ids
            )
            unsupported_numbers = set(
                _normalized_number_tokens(claim_text)
            ) - set(_normalized_number_tokens(cited_record_text))
            if unsupported_numbers:
                raise InvalidEvidenceError("Claim changes or introduces a number not present in its sources")
            cited_text = "\n".join(note_by_id[note_id].get("note_text", "") for note_id in source_note_ids)
            if _MEDICAL_ADVICE.search(claim_text):
                raise InvalidEvidenceError("Handoff output contains medical advice")
            if _VITAL_TERM.search(claim_text) and _VITAL_INTERPRETATION.search(claim_text):
                raise InvalidEvidenceError("Handoff output interprets vital signs")
            if section_name == "medication_changes":
                if not eligible_medications:
                    raise InvalidEvidenceError(
                        "Medication changes require a changed or discontinued medication record"
                    )
                matching_labels = [label for label in medication_labels if label in claim_text.casefold()]
                if not matching_labels or not all(
                    label in cited_text.casefold()
                    and any(
                        medication.get("medication_label", "").strip().casefold() == label
                        and medication.get("source_note_id", "") in source_note_ids
                        for medication in eligible_medications
                    )
                    for label in matching_labels
                ):
                    raise InvalidEvidenceError(
                        "Medication claim must cite a changed or discontinued record and a note mentioning it"
                    )
            if section_name in {"current_status", "watch_items"}:
                stale_ids = [
                    note_id
                    for note_id in source_note_ids
                    if note_id not in window_ids
                    or note_id != latest_by_event.get(
                        note_by_id[note_id].get("event_type", "").strip().casefold(), {}
                    ).get("visit_note_id")
                ]
                if stale_ids:
                    raise InvalidEvidenceError(
                        f"Claim in {section_name} cites an older note for its event type: {sorted(stale_ids)}"
                    )
            if section_name == "changes_since_last_visit" and not any(
                latest_id in source_note_ids and earlier_id in source_note_ids
                for latest_id, earlier_id in changed_pairs
            ):
                raise InvalidEvidenceError(
                    "Change claim must compare a changed latest-date note with an earlier same-type note"
                )
            is_medication_intake = _INTAKE_CLAIM.search(claim_text) and (
                _MEDICATION_SUBJECT.search(claim_text)
                or any(label in claim_text.casefold() for label in medication_labels)
            )
            if is_medication_intake and not _intake_is_negated(claim_text) and not any(
                note_by_id[note_id].get("medication_administered", "").casefold()
                not in {"", "not_recorded", "not recorded", "غير مسجل"}
                or (
                    _INTAKE_CLAIM.search(note_by_id[note_id].get("note_text", ""))
                    and not _intake_is_negated(note_by_id[note_id].get("note_text", ""))
                )
                for note_id in source_note_ids
            ):
                raise InvalidEvidenceError("Medication intake is not recorded in a cited note")
    covered_latest_ids = {
        note_id
        for claim in normalized["current_status"]
        for note_id in claim["source_note_ids"]
    }
    if latest_event_ids - covered_latest_ids:
        raise InvalidEvidenceError(
            "current_status must cover the latest note for every event type in the requested window"
        )
    return HandoffSummary.model_validate(normalized)


class HandoffService:
    def __init__(
        self,
        repository: HandoffRepository,
        provider: SummaryProvider | None = None,
        provider_factory: Callable[[], SummaryProvider] | None = None,
        *,
        allow_model_fallback: bool = True,
        allow_original_fallback: bool = True,
    ) -> None:
        if provider is None and provider_factory is None:
            raise ValueError("Provide a summary provider or provider factory")
        self.repository = repository
        self.provider = provider
        self.provider_factory = provider_factory
        self.allow_model_fallback = allow_model_fallback
        self.allow_original_fallback = allow_original_fallback

    def generate(
        self, care_file_id: str, language: str, window: int
    ) -> tuple[HandoffSummary, str | None, bool, bool]:
        care_file = self.repository.get_care_file(care_file_id)
        if care_file is None:
            raise UnknownCareFileError(care_file_id)
        if care_file.get("consent_flag") != "1":
            raise ConsentRequiredError(care_file_id)
        context = self.repository.get_context(care_file_id, window)
        if context is None:
            raise UnknownCareFileError(care_file_id)
        if not context.notes:
            empty = HandoffSummary.model_validate({})
            validated = validate_evidence(empty, context, language)
            return validated, None, context.older_notes_excluded, False
        items = build_handoff_items(context, language)
        all_translatable_items = [item for item in items if item.source_note_ids]
        translated_by_id = {
            item.item_id: item.text
            for item in all_translatable_items
            if is_in_requested_language(item, language)
        }
        translatable_items = [
            item for item in all_translatable_items if item.item_id not in translated_by_id
        ]
        provider = self.provider
        if translatable_items and provider is None:
            assert self.provider_factory is not None
            provider = self.provider_factory()
            self.provider = provider
        if provider is not None and hasattr(provider, "enable_backup"):
            provider.enable_backup = self.allow_model_fallback
        if translatable_items:
            assert provider is not None
            accepted, failures, used_model, provider_degraded = _get_translations(
                provider, translatable_items, language
            )
        else:
            accepted, failures, used_model, provider_degraded = {}, {}, None, False
        models_used = [used_model] if used_model else []
        translated_by_id.update(accepted)
        fallback_ids: set[str] = set()
        failure_checks: dict[str, str] = {}
        batch_provider_failure = any(check.startswith("provider_") for check in failures.values())
        if batch_provider_failure:
            if not self.allow_original_fallback:
                raise ProviderUnavailableError(
                    "Translation provider failed; this evaluation run is incomplete"
                )
            for item in translatable_items:
                if item.item_id in failures:
                    check = failures[item.item_id]
                    logger.warning("translation fallback check=%s item_id=%s", check, item.item_id)
                    translated_by_id[item.item_id] = item.fallback_text or item.text
                    fallback_ids.add(item.item_id)
                    failure_checks[item.item_id] = check
        else:
            retry_items = [item for item in translatable_items if item.item_id in failures]
            if retry_items:
                retry_accepted, retry_failures, retry_model, retry_degraded = _get_translations(
                    provider, retry_items, language
                )
                provider_degraded = provider_degraded or retry_degraded
                if retry_model:
                    models_used.append(retry_model)
                retry_provider_failure = any(
                    check.startswith("provider_") for check in retry_failures.values()
                )
                if retry_provider_failure and not self.allow_original_fallback:
                    raise ProviderUnavailableError(
                        "Translation provider failed during item retry; evaluation run is incomplete"
                    )
                translated_by_id.update(retry_accepted)
                for item in retry_items:
                    if item.item_id in retry_accepted:
                        continue
                    check = retry_failures.get(item.item_id, failures[item.item_id])
                    logger.warning("translation fallback check=%s item_id=%s", check, item.item_id)
                    translated_by_id[item.item_id] = item.fallback_text or item.text
                    fallback_ids.add(item.item_id)
                    failure_checks[item.item_id] = check

        sections: dict[str, list[HandoffClaim]] = {
            "current_status": [],
            "medication_changes": [],
            "watch_items": [],
            "changes_since_last_visit": [],
            "open_questions": [],
        }
        for item in items:
            translated = item.item_id not in fallback_ids
            if not item.source_note_ids:
                text = item.text
                translated = True
            else:
                text = translated_by_id.get(item.item_id, item.fallback_text or item.text)
            sections[item.section].append(
                HandoffClaim(
                    text=text,
                    source_note_ids=list(item.source_note_ids),
                    date=item.date,
                    translated=translated,
                    translation_check=failure_checks.get(item.item_id) if not translated else None,
                )
            )
        summary = HandoffSummary(**sections)
        if not translatable_items:
            model_used = None
        elif models_used:
            model_used = ",".join(dict.fromkeys(models_used))
        elif provider is not None and hasattr(provider, "last_used_model"):
            model_used = provider.last_used_model
        elif provider is not None:
            model_used = provider.model_name
        degraded = provider_degraded or any(
            check.startswith("provider_") for check in failure_checks.values()
        )
        return summary, model_used, context.older_notes_excluded, degraded


class ConsentRequiredError(PermissionError):
    """The family has not consented to process or share this care file."""
