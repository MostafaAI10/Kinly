# Kinly Team Integration Guide (Frontend & AI/ML Services)

## 1. Frontend Integration (React / Tailwind / Arabic RTL & English)

- **Base URL (local Docker):** `http://localhost:8000/api/v1`
- **Interactive OpenAPI / Swagger UI:** `http://localhost:8000/docs`
- **ReDoc:** `http://localhost:8000/redoc`
- **Authentication:** Bearer JWT in `Authorization: Bearer <access_token>` header; refresh via `POST /api/v1/auth/refresh` (rotating tokens — always persist the newly returned `refresh_token` immediately; replaying an old token revokes the entire session family).
- **Bilingual Support:** Send `Accept-Language: ar` or `en`, and pass `"language": "ar" | "en"` on ML endpoints (`/match`, `/price`, `/handoff/{care_file_id}`). All domain error responses include both `error.message` (EN) and `error.message_ar` (AR), and all notifications include `title_en/title_ar` and `body_en/body_ar`.
- **Mandatory Disclaimers:** Display the `disclaimer` field returned by `/match`, `/price`, and `/handoff/{care_file_id}` verbatim in the UI. Never display raw verification documents to family accounts.

## 2. Plugging In External AI/ML Microservices

The backend acts as the trusted API gateway and enforces all authentication, role/case authorization, PII redaction, schema validation, audit logging, and telemetry before and after calling any AI/ML service.

| Workstream | Owner | Env Var | Expected Downstream Route | Fallback Behavior |
|---|---|---|---|---|
| Caregiver Matching | Mostafa Abdelhamed | `MATCHING_SERVICE_URL` | `POST /match` | Two-stage hard-filter + weighted rule-based ranker |
| Care-History Handoff | Nayra Ahmed | `HANDOFF_SERVICE_URL` (or `LLM_API_BASE_URL` + `LLM_API_KEY`) | `POST /handoff/{care_file_id}` | Grounded extractive synthesizer with strict source-ID gate |
| Fee Recommendation | Omar Nasr | `FEE_SERVICE_URL` | `POST /price` | Calibrated area-tier + complexity baseline |

Every downstream call carries `X-Internal-API-Key: <ML_INTERNAL_API_KEY>`. See JSON contract schemas in [docs/api-contracts/](api-contracts/).

## 3. Dataset Alignment (`Datasets` Branch)

All controlled vocabularies (`EGYPT_AREAS`, `SKILLS`, `CONDITIONS`, `CERTIFICATIONS`, `SHIFT_TYPES`, `MOBILITY_LEVELS`, `CARE_COMPLEXITY_LEVELS`) are defined in `backend/app/core/vocabularies.py` to match `origin/Datasets/scripts/generate_dataset.py` 1:1. Run `python database/seeds/seed_from_datasets.py` to populate PostgreSQL directly from the `Datasets` Git branch.
