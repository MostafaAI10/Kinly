"""Fee Recommendation API.  Run:  uvicorn --app-dir src app:app --port 8003"""
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI
from pydantic import BaseModel, Field

from fee_predictor import FeePredictor

ARTIFACT_DIR = os.getenv("ARTIFACT_DIR", str(Path(__file__).resolve().parent.parent / "artifacts"))
state = {}


@asynccontextmanager
async def lifespan(app):
    state["predictor"] = FeePredictor(ARTIFACT_DIR)      # load the model once
    yield


app = FastAPI(title="Kinly Fee Recommendation API", version="1.0.0", lifespan=lifespan)


class PriceRequest(BaseModel):
    care_request_id: Optional[str] = Field(None, description="Returned unchanged so the platform can match the answer")
    hours_per_shift: float = Field(..., gt=0, le=24)
    shift_type: Literal["day", "night", "overnight"]
    care_complexity_score: int = Field(..., ge=1, le=3, description="1 = low, 2 = medium, 3 = high")
    medication_count: int = Field(..., ge=0, le=30)
    specialized_skill_required: Literal[0, 1]
    urgency: Literal["standard", "soon", "urgent"]
    area_tier: Literal["A", "B", "C"]
    caregiver_experience_years: Optional[float] = Field(None, ge=0, le=60, description="Leave empty if no caregiver yet")
    certification_count: Optional[int] = Field(None, ge=0, le=10, description="Leave empty if no caregiver yet")
    proposed_rate: Optional[float] = Field(None, gt=0, description="Total EGP for the whole shift. If sent, a signal is returned")


class PriceResponse(BaseModel):
    care_request_id: Optional[str]
    model_version: str
    low: int
    median: int
    high: int
    currency: Literal["EGP"]
    signal: Optional[Literal["below", "within", "above"]]
    drivers: list[str]
    notes: list[str]


@app.post("/price", response_model=PriceResponse)
def price(req: PriceRequest):
    result = state["predictor"].predict(req.model_dump(exclude={"care_request_id"}))
    return {"care_request_id": req.care_request_id, **result}


@app.get("/health")
def health():
    return {"status": "ok", "model_version": state["predictor"].version}


@app.get("/model-info")
def model_info():
    m = state["predictor"].meta
    return {k: m[k] for k in ("name", "version", "approach", "created", "feature_schema", "evaluation_test", "training_data")}
