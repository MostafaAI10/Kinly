# Caregiver Matching and Ranking

Hard filters, then an XGBoost learning-to-rank model, then SHAP-based reasons in English or Arabic. Model `matching-ranker-v1.0.0`. **Synthetic data only; suggestions, not decisions.**

## Results (test split, all candidates)
NDCG@5 **0.934** and P@1 **0.871**, against 0.682 for an equal-weight rule, 0.940 for the platform rule and a ceiling of 0.946. Read `docs/evaluation_report.md` before quoting these.

## Run
    pip install -r requirements.txt
    ML_INTERNAL_API_KEY=dev-key uvicorn --app-dir src app:app --port 8001
Interactive docs: http://localhost:8001/docs

## Train, test
    pip install -r requirements-dev.txt
    python src/train.py      # rebuilds artifacts/ from ../../datasets/matching/ with a fixed seed
    pytest

## Load the model in Python
    import sys; sys.path.insert(0, "src")
    from pathlib import Path
    from predictor import Ranker
    ranker = Ranker(Path("artifacts/matching-ranker-v1.0.0"))
    ranker.rank(request_dict, candidate_dicts, top_n=10, language="ar")

## Layout
| Path | Content |
|---|---|
| `src/features.py` | feature names, order, types, ranges, hard filters (shared by training and serving) |
| `src/train.py`, `metrics.py`, `baselines.py` | training, selection, evaluation |
| `src/predictor.py`, `app.py`, `schemas.py` | inference, explanations, API (`source_mode` + full `eligible_count` + `X-Internal-API-Key`) |
| `artifacts/` | model and `metadata.json` (features, metrics, canonical data SHA-256 hashes, Python 3.12 pinned versions) |
| `data/` | `expert_labelling_sheet.csv` (canonical training CSVs live in `../../datasets/matching/`) |
| `docs/` | evaluation report, integration guide, examples |
| `notebooks/` | walkthrough for the presentation |
