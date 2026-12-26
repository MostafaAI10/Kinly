import pytest
from fastapi.testclient import TestClient
from app import app

# Example request (a typical care request)
BASE = {"care_request_id": "REQ-1", "hours_per_shift": 8, "shift_type": "night", "care_complexity_score": 2,
        "medication_count": 3, "specialized_skill_required": 0, "urgency": "standard", "area_tier": "B",
        "caregiver_experience_years": 10, "certification_count": 2}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:       # starts the app, so the model is loaded
        yield c


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_model_info(client):
    assert client.get("/model-info").json()["name"] == "fee_recommendation"


def test_price_shape_and_order(client):
    r = client.post("/price", json=BASE)
    assert r.status_code == 200
    b = r.json()
    assert b["care_request_id"] == "REQ-1" and b["currency"] == "EGP"
    assert 0 < b["low"] <= b["median"] <= b["high"]
    assert b["signal"] is None                       # no proposed rate sent
    assert len(b["drivers"]) == 3


def test_signal_below_within_above(client):
    med = client.post("/price", json=BASE).json()["median"]
    for factor, expected in [(0.7, "below"), (1.0, "within"), (1.3, "above")]:
        r = client.post("/price", json={**BASE, "proposed_rate": med * factor})
        assert r.json()["signal"] == expected


def test_longer_shift_costs_more(client):
    short = client.post("/price", json={**BASE, "hours_per_shift": 4}).json()["median"]
    long_ = client.post("/price", json={**BASE, "hours_per_shift": 12}).json()["median"]
    assert long_ > short


def test_missing_caregiver_details_uses_defaults(client):
    body = {k: v for k, v in BASE.items() if k not in ("caregiver_experience_years", "certification_count")}
    r = client.post("/price", json=body)
    assert r.status_code == 200 and len(r.json()["notes"]) == 2


def test_hours_outside_training_range_gets_note(client):
    r = client.post("/price", json={**BASE, "hours_per_shift": 1})
    assert r.status_code == 200 and any("outside" in n for n in r.json()["notes"])


@pytest.mark.parametrize("change", [
    {"shift_type": "evening"}, {"area_tier": "D"}, {"hours_per_shift": 30}, {"hours_per_shift": 0},
    {"care_complexity_score": 5}, {"medication_count": -1}, {"proposed_rate": -50}, {"urgency": "now"},
])
def test_invalid_input_is_rejected(client, change):
    assert client.post("/price", json={**BASE, **change}).status_code == 422


def test_missing_required_field_is_rejected(client):
    body = {k: v for k, v in BASE.items() if k != "area_tier"}
    assert client.post("/price", json=body).status_code == 422
