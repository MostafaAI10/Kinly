"""Care-History Handoff Summary 5-Stage Controlled Pipeline (Section 6.2 & 11.3 — Nayra Ahmed).

Pipeline stages:
1. Retrieve: authorised CareFile context, active/changed medications, and recent `window` visit notes.
2. Protect: strip/pseudonymise direct identifiers (names, phones, national IDs, emails, addresses)
   BEFORE any data leaves the server.
3. Generate: call Nayra's external handoff service OR server-side external LLM API OR deterministic
   grounded extractive fallback.
4. Validate: enforce strict schema, verify EVERY referenced source_note_id belongs to the retrieved
   window, fill missing sections with 'not recorded' / 'غير مسجل', compute valid_source_reference_rate,
   and log any validation failures to `ml_invocation_logs`.
5. Render & Persist: attach mandatory bilingual non-medical-advice & direct-handover disclaimer,
   save to `handoff_summaries`, and return structured JSON.
"""

from __future__ import annotations

import json
import time
from decimal import Decimal
from typing import Any

import httpx
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.i18n import HANDOFF_DISCLAIMER, NOT_RECORDED_TOKEN, Language
from app.db.models.care_file import CareFile, Medication
from app.db.models.care_history import HandoffSummary, VisitNote
from app.db.models.governance import MLInvocationLog
from app.db.models.user import User
from app.schemas.ml import HandoffRequest, HandoffResponse, HandoffStatement
from app.services.pii_redactor import redact_pii

logger = structlog.get_logger(__name__)

HANDOFF_EXTRACTIVE_VERSION = "handoff-extractive-grounded-v1.0.0"
SECTION_KEYS = (
    "current_status",
    "medication_changes",
    "watch_items",
    "changes_since_last_visit",
    "open_questions",
)


def validate_and_ground_handoff_payload(
    raw_output: dict[str, Any],
    *,
    allowed_note_ids: set[str],
    language: Language,
) -> tuple[dict[str, list[HandoffStatement]], list[str], float, bool]:
    """Strictly validate handoff JSON and verify every cited note_id exists in retrieved sources.

    Returns (validated_sections, cited_sources, valid_source_reference_rate, had_validation_error).
    """
    not_recorded = NOT_RECORDED_TOKEN[language]
    had_validation_error = False
    validated: dict[str, list[HandoffStatement]] = {}
    cited_sources: set[str] = set()
    total_factual_statements = 0
    valid_referenced_statements = 0

    for section in SECTION_KEYS:
        raw_items = raw_output.get(section)
        if not isinstance(raw_items, list):
            if raw_items is not None:
                had_validation_error = True
            validated[section] = [HandoffStatement(text=not_recorded, source_note_ids=[])]
            continue

        cleaned_items: list[HandoffStatement] = []
        for entry in raw_items:
            if isinstance(entry, str):
                text = entry.strip()
                refs: list[str] = []
            elif isinstance(entry, dict):
                text = str(entry.get("text", "")).strip()
                raw_refs = entry.get("source_note_ids") or entry.get("sources") or []
                refs = [str(r).strip() for r in raw_refs if str(r).strip()]
            else:
                had_validation_error = True
                continue

            if not text:
                continue

            if text.lower() in ("not recorded", "غير مسجل"):
                cleaned_items.append(HandoffStatement(text=not_recorded, source_note_ids=[]))
                continue

            # Reject any unknown / hallucinated note IDs (Section 6.2 #4)
            unknown_refs = [ref for ref in refs if ref not in allowed_note_ids]
            if unknown_refs:
                had_validation_error = True
                # Drop hallucinated statements that rely exclusively on unknown note IDs
                valid_refs = [ref for ref in refs if ref in allowed_note_ids]
                if not valid_refs:
                    continue
                refs = valid_refs

            total_factual_statements += 1
            if refs:
                valid_referenced_statements += 1
                cited_sources.update(refs)

            cleaned_items.append(HandoffStatement(text=text, source_note_ids=refs))

        if not cleaned_items:
            cleaned_items = [HandoffStatement(text=not_recorded, source_note_ids=[])]

        validated[section] = cleaned_items

    # Respect top-level sources only if they exist in allowed_note_ids
    for src in raw_output.get("sources", []) if isinstance(raw_output.get("sources"), list) else []:
        src_str = str(src).strip()
        if src_str in allowed_note_ids:
            cited_sources.add(src_str)
        elif src_str:
            had_validation_error = True

    ref_rate = (
        round(valid_referenced_statements / total_factual_statements, 3)
        if total_factual_statements > 0
        else 1.0
    )
    return validated, sorted(cited_sources), ref_rate, had_validation_error


def _build_grounded_extractive_handoff(
    *,
    redacted_notes: list[dict[str, Any]],
    medications: list[Medication],
    language: Language,
) -> dict[str, Any]:
    """Deterministic zero-hallucination grounded baseline when no external LLM/service is configured."""
    not_recorded = NOT_RECORDED_TOKEN[language]
    current_status: list[dict[str, Any]] = []
    medication_changes: list[dict[str, Any]] = []
    watch_items: list[dict[str, Any]] = []
    changes_since_last_visit: list[dict[str, Any]] = []
    open_questions: list[dict[str, Any]] = []

    if not redacted_notes:
        return {
            "current_status": [{"text": not_recorded, "source_note_ids": []}],
            "medication_changes": [{"text": not_recorded, "source_note_ids": []}],
            "watch_items": [{"text": not_recorded, "source_note_ids": []}],
            "changes_since_last_visit": [{"text": not_recorded, "source_note_ids": []}],
            "open_questions": [{"text": not_recorded, "source_note_ids": []}],
            "sources": [],
        }

    # Latest 2 notes -> current status
    for note in redacted_notes[-2:]:
        prefix = f"[{note['visit_date']}] "
        current_status.append(
            {"text": f"{prefix}{note['redacted_text']}", "source_note_ids": [note["note_id"]]}
        )

    # Notes marked needs_follow_up or with red_flags -> watch_items
    for note in redacted_notes:
        if note["status_tag"] == "needs_follow_up" or note["red_flags"]:
            flag_suffix = f" ({', '.join(note['red_flags'])})" if note["red_flags"] else ""
            watch_items.append(
                {
                    "text": f"[{note['visit_date']}] {note['redacted_text']}{flag_suffix}",
                    "source_note_ids": [note["note_id"]],
                }
            )

    # Medication changes from notes mentioning medication_reminder or changed/discontinued meds linked to notes
    note_id_set = {n["note_id"] for n in redacted_notes}
    for med in medications:
        if med.status in ("changed", "discontinued"):
            linked_id = str(med.source_note_id) if med.source_note_id else None
            refs = [linked_id] if linked_id and linked_id in note_id_set else [redacted_notes[-1]["note_id"]]
            msg = (
                f"{med.name} ({med.dose}, {med.schedule}) — الحالة: {med.status}"
                if language == "ar"
                else f"{med.name} ({med.dose}, {med.schedule}) — status: {med.status}"
            )
            medication_changes.append({"text": msg, "source_note_ids": refs})

    for note in redacted_notes:
        if note["event_type"] == "medication_reminder" or note["medications_given"]:
            medication_changes.append(
                {"text": f"[{note['visit_date']}] {note['redacted_text']}", "source_note_ids": [note["note_id"]]}
            )

    # Compare last two visits for changes_since_last_visit
    if len(redacted_notes) >= 2:
        prev_note, latest_note = redacted_notes[-2], redacted_notes[-1]
        if prev_note["status_tag"] != latest_note["status_tag"]:
            change_txt = (
                f"تغيّر الوسم المسجل من '{prev_note['status_tag']}' إلى '{latest_note['status_tag']}' في {latest_note['visit_date']}."
                if language == "ar"
                else f"Recorded status tag shifted from '{prev_note['status_tag']}' to '{latest_note['status_tag']}' on {latest_note['visit_date']}."
            )
            changes_since_last_visit.append(
                {"text": change_txt, "source_note_ids": [prev_note["note_id"], latest_note["note_id"]]}
            )
        else:
            change_txt = (
                f"آخر تحديث مسجل بتاريخ {latest_note['visit_date']}: {latest_note['redacted_text']}"
                if language == "ar"
                else f"Latest recorded update on {latest_note['visit_date']}: {latest_note['redacted_text']}"
            )
            changes_since_last_visit.append(
                {"text": change_txt, "source_note_ids": [latest_note["note_id"]]}
            )

    # Open questions for notes marked not_recorded or family_update
    for note in redacted_notes:
        if note["status_tag"] == "not_recorded" or note["event_type"] == "family_update":
            q_txt = (
                f"مراجعة مطلوبة مع الأسرة بخصوص ملاحظة {note['visit_date']}: {note['redacted_text']}"
                if language == "ar"
                else f"Confirm details during direct handover regarding {note['visit_date']}: {note['redacted_text']}"
            )
            open_questions.append({"text": q_txt, "source_note_ids": [note["note_id"]]})

    return {
        "current_status": current_status[:4],
        "medication_changes": medication_changes[:4],
        "watch_items": watch_items[:4],
        "changes_since_last_visit": changes_since_last_visit[:3],
        "open_questions": open_questions[:3],
        "sources": [n["note_id"] for n in redacted_notes],
    }


async def generate_handoff_summary(
    db: AsyncSession,
    *,
    care_file: CareFile,
    payload: HandoffRequest,
    actor_user: User,
) -> HandoffResponse:
    """Execute the full 5-stage grounded handoff summary pipeline."""
    t0 = time.perf_counter()
    settings = get_settings()
    lang: Language = payload.language

    # Stage 1: Retrieve care context, medications, and recent visit notes
    meds = list(
        (
            await db.execute(
                select(Medication)
                .where(Medication.care_file_id == care_file.id)
                .order_by(Medication.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    notes_desc = list(
        (
            await db.execute(
                select(VisitNote)
                .where(VisitNote.care_file_id == care_file.id)
                .order_by(VisitNote.visited_at.desc())
                .limit(payload.window)
            )
        )
        .scalars()
        .all()
    )
    notes = list(reversed(notes_desc))  # Chronological order

    # Gather known direct identifiers to redact before anything leaves the server
    family_owner = await db.get(User, care_file.family_id)
    known_names = [care_file.patient_pseudonym]
    known_phones: list[str] = []
    known_emails: list[str] = []
    if family_owner is not None:
        known_names.append(family_owner.full_name)
        known_phones.append(family_owner.phone)
        known_emails.append(family_owner.email)
    if actor_user.full_name:
        known_names.append(actor_user.full_name)

    # Stage 2: Protect — redact/pseudonymise direct identifiers (Section 6.2 #2 & 11.3)
    total_redactions = 0
    redacted_notes: list[dict[str, Any]] = []
    allowed_note_ids: set[str] = set()

    for note in notes:
        canonical_note_id = note.external_ref or str(note.id)
        allowed_note_ids.add(canonical_note_id)
        red = redact_pii(
            note.free_text,
            known_names=known_names,
            known_phones=known_phones,
            known_emails=known_emails,
        )
        total_redactions += red.redactions_count
        redacted_notes.append(
            {
                "note_id": canonical_note_id,
                "visit_date": note.visited_at.date().isoformat(),
                "event_type": note.event_type,
                "status_tag": note.status_tag,
                "language": note.language,
                "redacted_text": red.text,
                "tasks_completed": note.tasks_completed,
                "medications_given": note.medications_given,
                "vitals": note.vitals,
                "red_flags": note.red_flags,
            }
        )

    sanitized_context = {
        "patient_age_band": care_file.patient_age_band,
        "conditions": care_file.conditions,
        "mobility_level": care_file.mobility_level,
        "care_complexity": care_file.care_complexity,
        "preferred_language": care_file.preferred_language,
        "medications": [
            {
                "name": m.name,
                "dose": m.dose,
                "schedule": m.schedule,
                "status": m.status,
            }
            for m in meds
        ],
        "notes": redacted_notes,
        "language": lang,
        "window": payload.window,
    }

    # Stage 3: Generate via External Service -> External LLM -> Grounded Extractive Fallback
    raw_output: dict[str, Any] | None = None
    model_version = HANDOFF_EXTRACTIVE_VERSION
    source_mode: str = "baseline_fallback"
    validation_failed_flag = False

    if settings.handoff_service_url:
        try:
            async with httpx.AsyncClient(timeout=settings.handoff_service_timeout_seconds) as client:
                resp = await client.post(
                    f"{settings.handoff_service_url.rstrip('/')}/handoff/{care_file.id}",
                    json=sanitized_context,
                    headers={"X-Internal-API-Key": settings.ml_internal_api_key},
                )
                resp.raise_for_status()
                raw_output = resp.json()
                model_version = str(raw_output.get("model_version", "external-handoff-service"))
                source_mode = "external_service"
        except Exception as exc:
            logger.warning("external_handoff_service_fallback", error=str(exc))
            raw_output = None

    if raw_output is None and settings.llm_api_base_url and settings.llm_api_key:
        try:
            system_prompt = (
                "You are a home-care shift handoff summarizer. Use ONLY facts present in the provided "
                "redacted visit notes. NEVER provide medical diagnosis or treatment advice. For any "
                f"section lacking recorded facts, output a single item with text '{NOT_RECORDED_TOKEN[lang]}' "
                "and empty source_note_ids. Every factual statement MUST cite exact note_id strings from "
                "the input notes. Respond ONLY with valid JSON containing keys: current_status, "
                "medication_changes, watch_items, changes_since_last_visit, open_questions (each a list of "
                '{"text": str, "source_note_ids": [str]}), and sources ([str]). '
                f"Write output text in {'Arabic' if lang == 'ar' else 'English'}."
            )
            body: dict[str, Any] = {
                "model": settings.llm_model,
                "temperature": 0.1,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": json.dumps(sanitized_context, ensure_ascii=False)},
                ],
            }
            if settings.llm_zero_data_retention:
                body["store"] = False
            async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
                resp = await client.post(
                    f"{settings.llm_api_base_url.rstrip('/')}/chat/completions",
                    json=body,
                    headers={
                        "Authorization": f"Bearer {settings.llm_api_key}",
                        "Content-Type": "application/json",
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                raw_output = json.loads(content)
                model_version = f"llm:{settings.llm_model}"
                source_mode = "external_llm"
        except Exception as exc:
            logger.warning("external_llm_handoff_fallback", error=str(exc))
            raw_output = None

    if raw_output is None:
        raw_output = _build_grounded_extractive_handoff(
            redacted_notes=redacted_notes,
            medications=meds,
            language=lang,
        )
        model_version = HANDOFF_EXTRACTIVE_VERSION
        source_mode = "baseline_fallback"

    # Stage 4: Strict Schema & Source Note ID Validation (Section 6.2 #4)
    validated_sections, cited_sources, valid_ref_rate, had_validation_err = (
        validate_and_ground_handoff_payload(
            raw_output,
            allowed_note_ids=allowed_note_ids,
            language=lang,
        )
    )
    if had_validation_err:
        validation_failed_flag = True
        # If an external LLM failed validation severely (0 cited sources when notes exist), fall back cleanly
        if source_mode != "baseline_fallback" and allowed_note_ids and not cited_sources:
            fallback_raw = _build_grounded_extractive_handoff(
                redacted_notes=redacted_notes,
                medications=meds,
                language=lang,
            )
            validated_sections, cited_sources, valid_ref_rate, _ = validate_and_ground_handoff_payload(
                fallback_raw,
                allowed_note_ids=allowed_note_ids,
                language=lang,
            )
            model_version = f"{HANDOFF_EXTRACTIVE_VERSION}+fallback"
            source_mode = "baseline_fallback"

    # Stage 5: Render & Persist
    disclaimer = HANDOFF_DISCLAIMER[lang]
    output_json = {
        section: [stmt.model_dump() for stmt in items]
        for section, items in validated_sections.items()
    }
    output_json["sources"] = cited_sources

    summary_row = HandoffSummary(
        care_file_id=care_file.id,
        generated_for_user_id=actor_user.id,
        language=lang,
        window_size=payload.window,
        output_json=output_json,
        source_note_ids=cited_sources,
        valid_source_reference_rate=Decimal(str(valid_ref_rate)),
        model_version=model_version,
        pii_redactions_count=total_redactions,
        disclaimer=disclaimer,
    )
    db.add(summary_row)
    await db.flush()

    db.add(
        MLInvocationLog(
            feature="handoff",
            model_version=model_version,
            source_mode=source_mode,
            actor_user_id=actor_user.id,
            entity_id=str(care_file.id),
            latency_ms=round((time.perf_counter() - t0) * 1000, 2),
            success=True,
            validation_failed=validation_failed_flag,
            score_summary_json={
                "notes_retrieved": len(notes),
                "cited_sources": len(cited_sources),
                "valid_source_reference_rate": valid_ref_rate,
                "pii_redactions_count": total_redactions,
            },
        )
    )

    return HandoffResponse(
        handoff_id=summary_row.id,
        care_file_id=care_file.id,
        language=lang,
        window=payload.window,
        current_status=validated_sections["current_status"],
        medication_changes=validated_sections["medication_changes"],
        watch_items=validated_sections["watch_items"],
        changes_since_last_visit=validated_sections["changes_since_last_visit"],
        open_questions=validated_sections["open_questions"],
        sources=cited_sources,
        valid_source_reference_rate=valid_ref_rate,
        pii_redactions_count=total_redactions,
        model_version=model_version,
        source_mode=source_mode,  # type: ignore[arg-type]
        disclaimer=disclaimer,
        created_at=summary_row.created_at,
    )
