import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app import app  # noqa: E402

# Example request (a typical care request)
BASE = {
    "care_request_id": "REQ-1",
    "hours_per_shift": 8,
    "shift_type": "night",
    "care_complexity_score": 2,
    "medication_count": 3,
    "specialized_skill_required": 0,
    "urgency": "standard",
    "area_tier": "B",
    "caregiver_experience_years": 10,
    "certification_count": 2,
}
KEY = {"X-Internal-API-Key": "test-fee-key"}


@pytest.fixture(scope="module")
def client():
    mp = pytest.MonkeyPatch()
    mp.setenv("ML_INTERNAL_API_KEY", "test-fee-key")
    mp.delenv("ALLOW_UNAUTHENTICATED", raising=False)
    with TestClient(app) as c:  # starts the app, so the model is loaded
        yield c
    mp.undo()


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["source_mode"] == "learned_model"


def test_internal_api_key_enforced(client):
    assert client.post("/price", json=BASE).status_code == 401
    assert client.post("/price", json=BASE, headers={"X-Internal-API-Key": "wrong"}).status_code == 401
    assert client.get("/model-info").status_code == 401


def test_model_info(client):
    r = client.get("/model-info", headers=KEY)
    assert r.status_code == 200
    assert r.json()["name"] == "fee_recommendation"


def test_price_shape_and_order(client):
    r = client.post("/price", json=BASE, headers=KEY)
    assert r.status_code == 200
    b = r.json()
    assert b["care_request_id"] == "REQ-1" and b["currency"] == "EGP"
    assert b["source_mode"] == "learned_model"
    assert 0 < b["low"] <= b["median"] <= b["high"]
    assert b["signal"] is None  # no proposed rate sent
    assert len(b["drivers"]) == 3


def test_flexible_shift_supported_with_assumption_note(client):
    day = client.post("/price", json={**BASE, "shift_type": "day"}, headers=KEY).json()
    night = client.post("/price", json={**BASE, "shift_type": "night"}, headers=KEY).json()
    flex = client.post("/price", json={**BASE, "shift_type": "flexible"}, headers=KEY)
    assert flex.status_code == 200
    b = flex.json()
    assert b["source_mode"] == "learned_model"
    assert day["median"] <= b["median"] <= night["median"] or night["median"] <= b["median"] <= day["median"]
    assert any("flexible" in n.lower() for n in b["notes"])


def test_signal_below_within_above(client):
    med = client.post("/price", json=BASE, headers=KEY).json()["median"]
    for factor, expected in [(0.7, "below"), (1.0, "within"), (1.3, "above")]:
        r = client.post("/price", json={**BASE, "proposed_rate": med * factor}, headers=KEY)
        assert r.json()["signal"] == expected


def test_longer_shift_costs_more(client):
    short = client.post("/price", json={**BASE, "hours_per_shift": 4}, headers=KEY).json()["median"]
    long_ = client.post("/price", json={**BASE, "hours_per_shift": 12}, headers=KEY).json()["median"]
    assert long_ > short


def test_missing_caregiver_details_uses_defaults(client):
    body = {k: v for k, v in BASE.items() if k not in ("caregiver_experience_years", "certification_count")}
    r = client.post("/price", json=body, headers=KEY)
    assert r.status_code == 200 and len(r.json()["notes"]) == 2


def test_hours_outside_training_range_gets_note(client):
    r = client.post("/price", json={**BASE, "hours_per_shift": 1}, headers=KEY)
    assert r.status_code == 200 and any("outside" in n for n in r.json()["notes"])


@pytest.mark.parametrize(
    "change",
    [
        {"shift_type": "evening"},
        {"area_tier": "D"},
        {"hours_per_shift": 30},
        {"hours_per_shift": 0},
        {"care_complexity_score": 5},
        {"medication_count": -1},
        {"proposed_rate": -50},
        {"urgency": "now"},
    ],
)
def test_invalid_input_is_rejected(client, change):
    assert client.post("/price", json={**BASE, **change}, headers=KEY).status_code == 422


def test_missing_required_field_is_rejected(client):
    body = {k: v for k, v in BASE.items() if k != "area_tier"}
    assert client.post("/price", json=body, headers=KEY).status_code == 422
