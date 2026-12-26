"""Caregiver Matching API.  Run:  uvicorn --app-dir src app:app --port 8001"""
from __future__ import annotations

import hmac
import logging
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException

from data import load_tables
from predictor import Ranker
from schemas import MatchRequest, MatchResponse

ROOT = Path(__file__).resolve().parents[1]
log = logging.getLogger("matching")
DISCLAIMER = {
    "en": "Ranking suggestions are decision support only (trained on synthetic data). People make the final choice.",
    "ar": "ترتيب المرشحين اقتراح للمساعدة فقط (النموذج مدرب على بيانات اصطناعية). القرار النهائي لكم.",
}
state: dict = {}


@asynccontextmanager
async def lifespan(app: FastAPI):
    default = ROOT / "artifacts" / "matching-ranker-v1.0.0"
    state["ranker"] = Ranker(Path(os.getenv("ARTIFACT_DIR", default)))
    state["key"] = os.getenv("ML_INTERNAL_API_KEY", "")
    state["open"] = os.getenv("ALLOW_UNAUTHENTICATED") == "1"
    state["demo"] = None
    demo_dir = os.getenv("DEMO_DATA_DIR")
    if demo_dir:
        cg, req, _ = load_tables(Path(demo_dir))
        state["demo"] = (req.set_index("request_id").to_dict("index"), cg.to_dict("records"))
    if not state["key"] and not state["open"]:
        log.error("ML_INTERNAL_API_KEY is not set: /match will refuse every call")
    yield


app = FastAPI(title="Kinly Caregiver Matching API", version="1.0.0", lifespan=lifespan)


def authorise(x_internal_api_key: str = Header("")):
    if state["open"]:
        return
    if not state["key"] or not hmac.compare_digest(x_internal_api_key.encode(), state["key"].encode()):
        raise HTTPException(401, "missing or invalid X-Internal-API-Key")


@app.post("/match", response_model=MatchResponse, dependencies=[Depends(authorise)])
def match(body: MatchRequest):
    started = time.perf_counter()
    if body.request is None:
        if state["demo"] is None:
            raise HTTPException(422, "'request' and 'candidates' are required (demo mode is off)")
        requests, caregivers = state["demo"]
        if body.care_request_id not in requests:
            raise HTTPException(404, "unknown demo care_request_id")
        need, candidates = requests[body.care_request_id], caregivers
    else:
        need, candidates = body.request.model_dump(), [c.model_dump() for c in body.candidates]
    out = state["ranker"].rank(need, candidates, body.top_n, body.language)
    # No personal data in logs: ids, counts and latency only.
    log.info("match request=%s model=%s mode=%s candidates=%d eligible=%d ms=%.1f", body.care_request_id,
             out["model_version"], out["source_mode"], len(candidates), out["eligible_count"],
             (time.perf_counter() - started) * 1000)
    return {"care_request_id": body.care_request_id, "disclaimer": DISCLAIMER[body.language], **out}


@app.get("/health")
def health():
    r = state["ranker"]
    return {
        "status": "ok" if r.booster is not None else "degraded",
        "model_version": r.version,
        "source_mode": r.source_mode,
    }


@app.get("/model-info", dependencies=[Depends(authorise)])
def model_info():
    r = state["ranker"]
    keys = ("name", "version", "algorithm", "created", "feature_schema_version", "features", "training_data", "evaluation")
    return {k: r.meta.get(k) for k in keys} | {"load_error": r.load_error}
