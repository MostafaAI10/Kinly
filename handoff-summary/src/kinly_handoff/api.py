"""FastAPI entry point for the Kinly handoff feature."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

from .data import DatasetNotFoundError, DatasetVersionError, HandoffRepository
from .provider import (
    OpenAICompatibleProvider,
    ProviderOutputError,
    ProviderRequestError,
    ProviderUnavailableError,
)
from .schemas import HandoffRequest, HandoffResponse
from .service import ConsentRequiredError, HandoffService, InvalidEvidenceError, UnknownCareFileError

app = FastAPI(title="Kinly Handoff API", version="0.1.0")


@app.exception_handler(DatasetNotFoundError)
async def dataset_not_found_handler(_request: Request, _error: DatasetNotFoundError) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": "Handoff dataset is unavailable"})


@app.exception_handler(DatasetVersionError)
async def dataset_version_handler(_request: Request, _error: DatasetVersionError) -> JSONResponse:
    return JSONResponse(
        status_code=503,
        content={"detail": "Dataset version mismatch; this service requires Kinly dataset 1.1.0"},
    )


@lru_cache(maxsize=1)
def get_service() -> HandoffService:
    return HandoffService(HandoffRepository(), provider_factory=OpenAICompatibleProvider)


@app.post("/handoff/{care_file_id}", response_model=HandoffResponse)
def create_handoff(
    care_file_id: str,
    payload: HandoffRequest,
    request_id: str | None = Header(default=None, alias="X-Request-ID"),
    service: HandoffService = Depends(get_service),
) -> HandoffResponse:
    """Generate an evidence-linked summary. Caller must enforce case authorization."""
    resolved_request_id = request_id or str(uuid4())
    try:
        summary, model_name, older_notes_excluded, degraded = service.generate(
            care_file_id, payload.language, payload.window
        )
    except UnknownCareFileError as error:
        raise HTTPException(status_code=404, detail="Care file not found") from error
    except ConsentRequiredError as error:
        raise HTTPException(status_code=403, detail="Consent is required for this care file") from error
    except (ProviderOutputError, InvalidEvidenceError) as error:
        raise HTTPException(status_code=502, detail="LLM output failed schema or grounding validation") from error
    except ProviderRequestError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    except ProviderUnavailableError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except DatasetVersionError as error:
        raise HTTPException(
            status_code=503,
            detail="Dataset version mismatch; this service requires Kinly dataset 1.1.0",
        ) from error
    except FileNotFoundError as error:
        raise HTTPException(status_code=503, detail="Handoff dataset is unavailable") from error

    sources = list(dict.fromkeys(
        note_id
        for section_name in (
            "current_status",
            "medication_changes",
            "watch_items",
            "changes_since_last_visit",
            "open_questions",
        )
        for claim in getattr(summary, section_name)
        for note_id in claim.source_note_ids
    ))
    return HandoffResponse(
        care_file_id=care_file_id,
        request_id=resolved_request_id,
        language=payload.language,
        generated_at=datetime.now(UTC).isoformat(),
        model=model_name,
        degraded=degraded,
        older_notes_excluded=older_notes_excluded,
        current_status=summary.current_status,
        medication_changes=summary.medication_changes,
        watch_items=summary.watch_items,
        changes_since_last_visit=summary.changes_since_last_visit,
        open_questions=summary.open_questions,
        sources=sources,
        notice=(
            "This summary supports, and does not replace, a direct handover."
            if payload.language == "en"
            else "هذا الملخص مساعد للتسليم ولا يستبدل التسليم المباشر."
        ),
    )
