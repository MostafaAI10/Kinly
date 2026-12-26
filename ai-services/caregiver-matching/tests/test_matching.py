import copy
import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from app import app  # noqa: E402
from data import build_table, load_tables  # noqa: E402
from features import FEATURES, area_distance_km, pair_features  # noqa: E402
from predictor import FALLBACK_VERSION, Ranker  # noqa: E402
from schemas import MatchRequest  # noqa: E402

EXAMPLE = MatchRequest.model_config["json_schema_extra"]["example"]
KEY = {"X-Internal-API-Key": "test-key"}
ART = ROOT / "artifacts" / "matching-ranker-v1.0.0"
CANONICAL_DATA = Path(
    os.environ.get(
        "CANONICAL_DATA_DIR",
        next(
            (str(p / "datasets" / "matching") for p in [ROOT, *ROOT.parents] if (p / "datasets" / "matching").exists()),
            "/datasets/matching",
        ),
    )
)


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("ML_INTERNAL_API_KEY", "test-key")
    monkeypatch.delenv("ALLOW_UNAUTHENTICATED", raising=False)
    monkeypatch.setenv("DEMO_DATA_DIR", str(CANONICAL_DATA))
    with TestClient(app) as c:
        yield c


def payload(**changes):
    body = copy.deepcopy(EXAMPLE)
    base = body["candidates"][0]
    body["candidates"] = [base | {"caregiver_id": "good"}] + [base | {"caregiver_id": k} | v for k, v in changes.items()]
    return body


def ids(response):
    assert response.status_code == 200, response.text
    return [r["caregiver_id"] for r in response.json()["results"]]


def test_health_and_auth(client):
    assert client.get("/health").json() == {
        "status": "ok",
        "model_version": "matching-ranker-v1.0.0",
        "source_mode": "learned_model",
    }
    assert client.post("/match", json=EXAMPLE).status_code == 401
    assert client.post("/match", json=EXAMPLE, headers={"X-Internal-API-Key": "wrong"}).status_code == 401


def test_contract(client):
    r = client.post("/match", json=EXAMPLE, headers=KEY).json()
    assert r["care_request_id"] == EXAMPLE["care_request_id"] and r["eligible_count"] == 1
    assert r["source_mode"] == "learned_model"
    top = r["results"][0]
    assert 0 <= top["score"] <= 1 and 2 <= len(top["reasons"]) <= 3


def test_hard_filters(client):
    body = payload(far={"area": "Minya", "governorate": "Minya"}, busy={"available_days": ["Sun"]},
                   wrong_shift={"available_shift_types": ["night"]}, unverified={"verification_status": "pending"})
    assert ids(client.post("/match", json=body, headers=KEY)) == ["good"]


def test_better_caregiver_ranks_higher_and_top_n(client):
    body = payload(worse={"specialties": [], "available_days": ["Mon"], "hourly_fee_egp": 600, "rating": 3.0})
    assert ids(client.post("/match", json=body, headers=KEY)) == ["good", "worse"]
    r_top1 = client.post("/match", json=body | {"top_n": 1}, headers=KEY).json()
    assert [x["caregiver_id"] for x in r_top1["results"]] == ["good"]
    assert r_top1["eligible_count"] == 2
    assert r_top1["source_mode"] == "learned_model"


def test_new_caregiver_is_ranked_without_invented_reasons(client):
    body = payload(new={"rating": 0, "hourly_fee_egp": 0, "experience_years": 0})
    res = client.post("/match", json=body, headers=KEY).json()["results"]
    new = next(r for r in res if r["caregiver_id"] == "new")
    assert not any(w in " ".join(new["reasons"]) for w in ("Rated", "Fee", "fee", "years", "Responds"))


def test_arabic(client):
    r = client.post("/match", json=EXAMPLE | {"language": "ar"}, headers=KEY).json()
    assert all(any("\u0600" <= ch <= "\u06ff" for ch in s) for s in r["results"][0]["reasons"])


@pytest.mark.parametrize("change", [{"top_n": 0}, {"language": "fr"}, {"candidates": None}])
def test_invalid_input(client, change):
    assert client.post("/match", json=EXAMPLE | change, headers=KEY).status_code == 422


def test_duplicate_and_empty_candidates(client):
    dup = EXAMPLE | {"candidates": EXAMPLE["candidates"] * 2}
    assert client.post("/match", json=dup, headers=KEY).status_code == 422
    assert ids(client.post("/match", json=EXAMPLE | {"candidates": []}, headers=KEY)) == []


def test_demo_mode(client):
    r = client.post("/match", json={"care_request_id": "MR00002", "top_n": 3}, headers=KEY)
    assert len(ids(r)) <= 3
    assert client.post("/match", json={"care_request_id": "nope"}, headers=KEY).status_code == 404


def test_fallback_when_artifact_missing(tmp_path):
    ranker = Ranker(tmp_path)
    out = ranker.rank(EXAMPLE["request"], EXAMPLE["candidates"], 5)
    assert out["model_version"] == FALLBACK_VERSION and out["source_mode"] == "rule_fallback" and out["results"][0]["reasons"]


def test_tampered_model_is_rejected(tmp_path):
    for f in ART.iterdir():
        (tmp_path / f.name).write_bytes(f.read_bytes())
    with open(tmp_path / "model.json", "ab") as fh:
        fh.write(b" ")
    assert Ranker(tmp_path).booster is None


def test_features_reproduce_the_released_csv():
    """Features computed by the serving code equal the dataset's own columns."""
    import pandas as pd
    t = build_table(CANONICAL_DATA)
    p = pd.read_csv(CANONICAL_DATA / "matching_pairs.csv").sort_values(["request_id", "caregiver_id"]).reset_index(drop=True)
    for col in ("specialty_coverage", "availability_overlap", "fee_ratio", "language_fit"):
        assert (t[col] - p[col]).abs().max() < 0.0015, col
    # Only documented difference: a 'flexible' request accepts any shift when served.
    _, req, _ = load_tables(CANONICAL_DATA)
    fixed = ~t.request_id.isin(req[req.requested_shift_type == "flexible"].request_id)
    assert (t.shift_match[fixed] == p.shift_match[fixed]).all()
    assert not set(FEATURES) & {"latent_suitability_score", "simulated_outcome", "relevance_grade"}


def test_monotonic():
    import xgboost as xgb
    import pandas as pd
    from features import MONOTONE
    ranker = Ranker(ART)
    sample = build_table(CANONICAL_DATA)[FEATURES].sample(200, random_state=0)
    for name, sign in zip(FEATURES, MONOTONE):
        low, high = sample.copy(), sample.copy()
        low[name], high[name] = sample[name].min(), sample[name].max()
        diff = ranker.booster.predict(xgb.DMatrix(high)) - ranker.booster.predict(xgb.DMatrix(low))
        assert (sign * diff >= -1e-5).all(), name


def test_shap_matches_shap_library():
    shap = pytest.importorskip("shap")
    import numpy as np
    import xgboost as xgb
    ranker = Ranker(ART)
    x = build_table(CANONICAL_DATA)[FEATURES].head(50)
    native = ranker.booster.predict(xgb.DMatrix(x), pred_contribs=True)[:, :-1]
    try:
        lib = shap.TreeExplainer(ranker.booster).shap_values(x)
    except (ValueError, TypeError) as exc:
        pytest.skip(f"installed shap cannot parse this XGBoost model: {exc}")
    assert np.allclose(native, lib, atol=1e-3)
