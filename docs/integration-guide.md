# Kinly Integration Guide (Frontend, Backend & AI/ML Microservices)

> For the detailed frontend-to-backend route catalog, error schema, auth refresh protocol, and testing checklist authored by the frontend workstream, also see [frontend/integration.md](../frontend/integration.md) and [frontend/README.md](../frontend/README.md).

## 1. Public vs. Internal Contract Boundary

- **Public Client Surface (`frontend/` -> `backend:8000` via `/api/v1/*`):** The official bilingual React 19 + TanStack Start + Tailwind v4 client (imported from `feature/frontend`, Arabic RTL & English LTR) communicates **only** with the FastAPI platform API under `${VITE_API_BASE_URL}/api/v1/*` (`http://localhost:8000` by default; `ALLOWED_ORIGINS` includes `http://localhost:3000`, `http://localhost:5173`, and `http://localhost:8080`). The browser never receives `ML_INTERNAL_API_KEY`, S3 root credentials, PostgreSQL credentials, or direct URLs to `matching:8001` / `fee:8003`.
- **Internal Microservice Surface (`backend:8000` -> `matching:8001` & `fee:8003`):** Both ML containers enforce `X-Internal-API-Key` (`hmac.compare_digest`, `ALLOW_UNAUTHENTICATED=0` in Compose) on all prediction and model-info routes.

## 2. Execution Paths & Honest `source_mode` Reporting

| Feature | Real Learned-Model Path (Default in Compose) | Service Internal Fallback | Backend Local Baseline Fallback |
|---|---|---|---|
| **Caregiver Matching** | `backend` -> `http://matching:8001/match` (XGBoost `matching-ranker-v1.0.0`, TreeSHAP) -> `source_mode: "external_service"` | If matching artifact fails SHA-256/load, service returns `source_mode: "rule_fallback"` -> backend surfaces `source_mode: "external_rule_fallback"` | If `MATCHING_SERVICE_URL=""` or HTTP/auth fails -> backend local rule ranker (`source_mode: "baseline_fallback"`, `fallback_reason` set) |
| **Fee Recommendation** | `backend` -> `http://fee:8003/price` (LightGBM CQR `1.0.0`, TreeExplainer SHAP, `proposed_rate` mapped, `flexible` supported, `notes` surfaced) -> `source_mode: "external_service"` | N/A (artifact validated on container startup) | If `FEE_SERVICE_URL=""` or HTTP/auth fails -> backend calibrated baseline (`source_mode: "baseline_fallback"`, `fallback_reason` & note set) |
| **Care-History Handoff** | No external handoff microservice branch exists yet (`HANDOFF_SERVICE_URL=""`) | Optional server-side LLM API when `LLM_API_BASE_URL` + `LLM_API_KEY` set (`source_mode: "external_llm"`) | **Active MVP default:** 5-stage PII-redacted grounded extractive synthesizer with strict source-ID validation (`source_mode: "baseline_fallback"`) |

## 3. Canonical Datasets (`datasets/`)

All synthetic CSVs (`v1.0.0`, seed `20261218`) are packaged once under `datasets/` with SHA-256 checksums in `datasets/metadata/checksums.json` and referenced by both model metadata files and `database/seeds/seed_from_datasets.py` (copied into `/app/datasets` inside the backend image so container seeding requires neither `.git` nor `git`).
