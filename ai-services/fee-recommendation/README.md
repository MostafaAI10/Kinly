# Kinly — Fee Recommendation Service

Suggests a fair **low / median / high** fee (EGP per shift) for a care request and tells whether a proposed rate is **below / within / above** that range. Owner: Omar Nasr.

> All data is synthetic. Results show how the system behaves under our assumptions, not real-world accuracy.

## How it works
1. LightGBM **quantile models** (10% / 50% / 90%) predict the fee **per hour**; the result is multiplied by the shift length.
2. A **conformal calibration** step adjusts the range so about 80% of real fees should fall inside it.
3. **SHAP** explains each suggestion in short sentences (`drivers`).

## Results (test set, synthetic data)
| Metric | Value |
|---|---|
| Median error (MAE) | **39.3 EGP** (baseline: 95.5 EGP) |
| Average error | 5.1% of the fee |
| Range coverage | 80.4% (target 80%) |
| Average range width | about 126 EGP |

Known limitation: on the test set, 24h shifts show lower coverage (65%), but there are only 40 such requests. A larger cross-validated check on 245 24h requests gives about 79%, so this is likely small-sample noise. Recheck with real data. Details are in the notebook (sections 8 and 12).

## Folder structure
```text
fee-recommendation/
├── README.md
├── requirements.txt
├── Dockerfile
├── artifacts/        fee_model_v1.joblib, fee_model_v1_metadata.json, fee_reference.json
├── notebooks/        full notebook (local) + Kaggle version
├── src/              fee_features.py, fee_predictor.py, app.py
├── tests/            test_api.py
└── docs/             integration.md   (for the platform team)
```

## Quick start
```bash
pip install -r requirements.txt
ML_INTERNAL_API_KEY=dev-key uvicorn --app-dir src app:app --port 8003  # API docs: http://localhost:8003/docs
pip install -r requirements-dev.txt
pytest tests -q
```
Docker:
```bash
docker build -t kinly-fee .
docker run -e ML_INTERNAL_API_KEY=dev-key -p 8003:8003 kinly-fee
```
The model is loaded once at startup. Set `ARTIFACT_DIR` to use another artifact folder. All `/price` and `/model-info` calls require `X-Internal-API-Key` matching `ML_INTERNAL_API_KEY` (set `ALLOW_UNAUTHENTICATED=1` only for local standalone testing). Shift types `day`, `night`, `overnight`, and `flexible` (averaged `day`/`night` LightGBM predictions with explicit assumption note) are supported.

## Example
Request:
```json
POST /price
{"care_request_id": "REQ-1042", "hours_per_shift": 12, "shift_type": "night", "care_complexity_score": 3,
 "medication_count": 5, "specialized_skill_required": 1, "urgency": "soon", "area_tier": "A",
 "proposed_rate": 1000}
```
Response:
```json
{"care_request_id": "REQ-1042", "model_version": "1.0.0", "low": 1215, "median": 1329, "high": 1460,
 "currency": "EGP", "signal": "below",
 "drivers": ["Shift length (12) raises the fee by about 244 EGP vs. an average request",
             "Care complexity (3) raises the fee by about 89 EGP vs. an average request",
             "Area tier (A) raises the fee by about 69 EGP vs. an average request"],
 "notes": ["Caregiver experience not provided: assumed typical value 13.",
           "Caregiver certifications not provided: assumed typical value 1."]}
```
Other endpoints: `GET /health`, `GET /model-info`. Full contract: `docs/integration.md`.

## Artifacts (versioned)
| File | Content |
|---|---|
| `fee_model_v1.joblib` | 3 quantile models, calibration shift, feature list |
| `fee_model_v1_metadata.json` | name, version, data, feature schema, parameters, metrics, library versions |
| `fee_reference.json` | typical caregiver values, average shift length (needed by the API) |

Model files depend on the reconciled library versions listed in `artifacts/fee_model_v1_metadata.json` and `requirements.txt` (Python 3.12, LightGBM 4.6.0, scikit-learn 1.6.1, NumPy 2.1.3, SHAP 0.54.1, joblib 1.6.0). Canonical training CSVs and SHA-256 hashes live in `../../datasets/fee_recommendation/`.

## Retraining
1. Run the notebook (`notebooks/kinly_fee_recommendation_kaggle.ipynb` on Kaggle, or the local one).
2. Copy `fee_model_v1.joblib` and `fee_model_v1_metadata.json` into `artifacts/`.
3. Run `pytest tests -q`, then bump the version if the model changed.

## Limitations
- Synthetic training data; real prices will differ. Recalibrate and validate over time with real bookings.
- The range is an estimate, not a binding price.
- Reliable only for shift lengths seen in training (2 to 24 hours).
- If the caregiver is not known yet, typical experience and certifications are assumed (returned in `notes`).
