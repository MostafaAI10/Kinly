"""Validated public schemas for grounded handoff summaries."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PROMPT_VERSION = "1.5.0"
SCHEMA_VERSION = "1.5.0"
NOT_RECORDED_EN = "not recorded"
NOT_RECORDED_AR = "غير مسجل"


class HandoffClaim(BaseModel):
    """One concise statement and the visit notes that support it."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str = Field(min_length=1, max_length=10000)
    source_note_ids: list[str] = Field(default_factory=list, max_length=20)
    date: str | None = None
    translated: bool = True
    translation_check: str | None = None


class TranslationItem(BaseModel):
    """Opaque text unit sent to the language model; it carries no evidence IDs."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    item_id: str = Field(min_length=1, max_length=80)
    text: str = Field(min_length=1, max_length=10000)


class TranslationResponse(BaseModel):
    """Strict provider response containing only opaque item IDs and translated text."""

    model_config = ConfigDict(extra="forbid")

    items: list[TranslationItem]


class HandoffSummary(BaseModel):
    """The five top-level summary sections and their evidence-backed claims."""

    model_config = ConfigDict(extra="forbid")

    current_status: list[HandoffClaim] = Field(default_factory=list)
    medication_changes: list[HandoffClaim] = Field(default_factory=list)
    watch_items: list[HandoffClaim] = Field(default_factory=list)
    changes_since_last_visit: list[HandoffClaim] = Field(default_factory=list)
    open_questions: list[HandoffClaim] = Field(default_factory=list)
    notice: str = "This summary supports, and does not replace, a direct handover."


class HandoffResponse(BaseModel):
    """Top-level API contract; summary sections are not nested."""

    care_file_id: str
    request_id: str
    language: str
    generated_at: str
    model: str | None
    degraded: bool
    prompt_version: str = PROMPT_VERSION
    schema_version: str = SCHEMA_VERSION
    older_notes_excluded: bool
    current_status: list[HandoffClaim]
    medication_changes: list[HandoffClaim]
    watch_items: list[HandoffClaim]
    changes_since_last_visit: list[HandoffClaim]
    open_questions: list[HandoffClaim]
    sources: list[str]
    notice: str


class HandoffRequest(BaseModel):
    """Validated JSON request body."""

    model_config = ConfigDict(extra="forbid")

    language: Literal["ar", "en"] = "en"
    window: int = Field(default=10, ge=1, le=30)
