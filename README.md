# Kinly - Trusted Home Care, Continuous Care Records

![image alt](https://github.com/MostafaAI10/Kinly/blob/224d9828d4657f8f54aab8e8bf79eaf65f30aa56/Banner.png)

> An AI-powered bilingual (Arabic RTL / English) home-care platform connecting families in Egypt with admin-verified nurses and caregivers through shared, permission-controlled care records.

**Project:** NGO - 
**Institution:** SUTECH  
**Active Branch:** `main` / `integration` (uniting the platform backend, official bilingual React 19 + TanStack Start frontend, canonical `datasets/` v1.1.0, XGBoost Caregiver Matching service, LightGBM CQR Fee Recommendation service, and LLM Care-History Handoff Summary service)

> **Important:** All MVP datasets, seeded accounts, care records, visit notes, and model training tables are **100% synthetic**. Kinly provides decision support only - never medical diagnosis, treatment advice, emergency response, or binding market prices. Final decisions always remain with people.



https://github.com/user-attachments/assets/de4feaf3-b649-466c-af1b-f4ccd08ab31b



---

## Quick Context for Engineers & AI Agents

| Property | Value |
|---|---|
| **Platform Stack** | React 19 + TanStack Start/Router/Query + Tailwind CSS v4 + Radix UI (Arabic RTL / English LTR, Nitro SSR) · Python `3.12` FastAPI `0.115.14` + Gunicorn/Uvicorn · SQLAlchemy `2.0` (asyncpg) · Alembic `1.14.1` |
| **AI/ML Microservices** | `ai-services/caregiver-matching` (XGBoost `3.5.0` LambdaMART + TreeSHAP, port `8001`) · `ai-services/handoff-summary` (`kinly-handoff` v0.1.0 LLM pipeline, optional profile `handoff-llm`, port `8002`) · `ai-services/fee-recommendation` (LightGBM `4.6.0` CQR + SHAP `0.54.1`, port `8003`) |
| **Data & Infra** | PostgreSQL `16-alpine` (22 tables, 2 Alembic migrations) · Redis `7-alpine` (rate limiting + JWT JTI denylist) · Private S3 (`cgr.dev/chainguard/minio:latest`) · Canonical synthetic datasets v1.1.0 packaged once under [datasets/](datasets/README.md) |
| **Automated Tests** | **Backend:** **24 / 24 passed** (**13 unit + 11 integration**, **88%** statement coverage, 0 `ruff` errors) · **Matching:** **15 passed, 1 skipped** · **Fee:** **18 / 18 passed** · **Frontend:** `oxlint` 0 errors, `tsc` 0 errors, `vitest` 1/1 passed, **18 / 18** `frontend/integration.md` live checklist passed · **Dataset Validator:** **PASS** |
| **Live 7-Container Footprint** | **628.1 MiB** combined RAM (`frontend` 14.4 MiB, `backend` 254.1 MiB, `matching` 86.8 MiB, `fee` 139.6 MiB, `postgres` 63.4 MiB, `redis` 5.8 MiB, `minio` 64.1 MiB) |
| **Interactive Endpoints** | Web App: `http://localhost:3000` · Swagger UI: `http://localhost:8000/docs` · Matching Docs: `http://localhost:8001/docs` · Fee Docs: `http://localhost:8003/docs` |

### One-Command Full-Stack Quickstart

```powershell
# Windows (PowerShell) — creates .env if missing, builds & starts all 7 services, waits for readiness:
.\run.ps1
```

```bash
# macOS / Linux (Bash):
chmod +x run.sh && ./run.sh
```

Or run Docker Compose manually:

```bash
# 1. Copy environment template (never commit .env)
cp .env.example .env

# 2. Build and start all 7 services (postgres, redis, minio, matching, fee, backend, frontend)
#    Runs Alembic migrations to head (9b4e2f1c7a10) and initializes the private S3 bucket automatically
docker compose up -d --build

# 3. Verify health across all services
curl http://localhost:8000/health
curl http://localhost:8000/ready
curl http://localhost:8001/health   # {"status":"ok","model_version":"matching-ranker-v1.0.0","source_mode":"learned_model"}
curl http://localhost:8003/health   # {"status":"ok","model_version":"1.0.0","source_mode":"learned_model"}

# 4. Default showcase accounts (5 families, 5 caregivers, 5 admins + full demo scenario) are seeded
#    automatically on container boot (AUTO_SEED_SHOWCASE=true in non-production). You can also re-run
#    idempotently or load extra synthetic dataset rows (works inside container without git/.git):
docker compose exec backend python /app/database/seeds/seed_showcase.py
docker compose exec backend python /app/database/seeds/seed_from_datasets.py --limit-caregivers 60 --limit-care-files 30 --limit-requests 30
```

> **Host Port Overrides:** If any default host port (`3000`, `5432`, `6379`, `8000`, `8001`, `8003`, `9000`, `9001`) is occupied locally, set `FRONTEND_PORT`, `BACKEND_PORT`, `MATCHING_PORT`, `FEE_PORT`, `POSTGRES_PORT`, `REDIS_PORT`, `MINIO_API_PORT`, `MINIO_CONSOLE_PORT`, and `S3_PUBLIC_ENDPOINT_URL` in `.env` or your shell environment before running `docker compose up -d --build`.

---

## 1. Execution Truth Table: Real Code vs. Learned-Model Path vs. Fallback

Every component in this integrated repository is explicitly classified below so reviewers and operators can distinguish real execution paths from fallbacks at a glance:

| Subsystem | Implementation Status | Default Runtime Path in Compose | Fallback / Degraded Path | Observability (`source_mode` / Logs) |
|---|---|---|---|---|
| **Platform Core & Auth** (`backend/`) | **Real production-grade code** | FastAPI + PostgreSQL 16 (22 tables) + Redis 7 + private Chainguard MinIO | Redis rate-limiter fail-open if Redis unreachable | Structured JSON logs, `audit_logs`, `/health`, `/ready`, `/metrics` |
| **Bilingual Web Client** (`frontend/`) | **Real React 19 + TanStack Start app** *(from `feature/frontend`)* | React 19 + TanStack Start/Router/Query + Tailwind v4 + Radix UI (Arabic RTL / English LTR) served by Nitro on `:3000` in Docker (or `npm run dev` on `:8080`), talking strictly to `${VITE_API_BASE_URL}/api/v1/*` | None — strictly consumes public `/api/v1/*` OpenAPI; never exposes `ML_INTERNAL_API_KEY` or internal service URLs | 71 call sites audited (0 mismatches), `oxlint` 0 errors, 18/18 `frontend/integration.md` checklist verified live |
| **Caregiver Matching** (`ai-services/caregiver-matching/`) | **Real learned-model service** | `backend` -> `POST http://matching:8001/match` with `X-Internal-API-Key` -> **XGBoost `3.5.0` `matching-ranker-v1.0.0`** + TreeSHAP EN/AR reasons (`source_mode: "external_service"`) | 1) If matching artifact fails SHA-256/load: service runs internal rule path (`source_mode: "rule_fallback"`) -> backend surfaces **`external_rule_fallback`**.<br>2) If service unreachable/401/5xx or `MATCHING_SERVICE_URL=""`: backend runs local 2-stage rule baseline -> **`baseline_fallback`** + explicit `fallback_reason`. | `source_mode`, `fallback_reason`, `match_feedback`, `ml_invocation_logs`, `/api/v1/admin/ml-monitoring` |
| **Fee Recommendation** (`ai-services/fee-recommendation/`) | **Real learned-model service** | `backend` -> `POST http://fee:8003/price` with `X-Internal-API-Key` -> **LightGBM `4.6.0` CQR `1.0.0`** + SHAP `0.54.1` drivers + `notes` + native `flexible` shift midpoint (`source_mode: "external_service"`) | If service unreachable/401/5xx or `FEE_SERVICE_URL=""`: backend runs calibrated area-tier baseline -> **`baseline_fallback`** + explicit `fallback_reason` + fallback note. | `source_mode`, `notes`, `fallback_reason`, `ml_invocation_logs`, `/api/v1/admin/ml-monitoring` |
| **Care-History Handoff** (`ai-services/handoff-summary/` + `backend/app/services/ml_handoff_service.py`) | **Real LLM microservice (`kinly-handoff` v0.1.0) + real backend 5-stage extractive fallback** | **`baseline_fallback` active by default when no external `LLM_API_KEY` is configured** (`HANDOFF_SERVICE_URL=""`): retrieves live PostgreSQL care file, meds & notes -> EN/AR PII redaction -> grounded extractive synthesis -> strict source-ID validation (`valid_source_reference_rate = 1.0`) | Launch `ai-services/handoff-summary` via `docker compose --profile handoff-llm up -d --build` with `LLM_API_KEY`, `LLM_MODEL`, `LLM_API_BASE_URL` (`KINLY_DATASET_PATH=/datasets` v1.1.0), or set `LLM_API_BASE_URL` + `LLM_API_KEY` on backend (`source_mode: "external_llm"`). | `source_mode`, `valid_source_reference_rate`, `pii_redactions_count`, `handoff_summaries`, `ml_invocation_logs` |
| **Canonical Synthetic Datasets** (`datasets/`) | **Real packaged data v1.0.0** | Single canonical copy under `datasets/` (seed `20261218`), copied into backend image (`/app/datasets`), SHA-256 checksums recorded in `datasets/metadata/checksums.json` and both model metadata JSONs | Optional `--git-ref` override in `seed_from_datasets.py` | Validated by `datasets/scripts/validate_dataset.py` (`PASS`) |

---

## 2. Product Scope, Team Allocation & Workstreams (Preserved from `main`)

### 2.1 Project Overview

Kinly is a bilingual (Arabic/English) web platform designed to connect families in Egypt who need professional home care for an elderly relative with verified nurses and caregivers.

Families create a care file for the person receiving care, publish care requests, review caregiver recommendations and offers, and manage bookings. Caregivers create professional profiles, respond to requests, and record visit updates. Each authorised visit contributes to a shared care history, helping the next caregiver understand the patient's recorded situation.

Three AI/ML capabilities support the platform:

1. **Caregiver Matching and Ranking:** ranks eligible caregivers for a care request and provides human-readable reasons.
2. **Care-History Handoff Summary:** turns recent care records and visit notes into a structured handoff summary.
3. **Fee Recommendation:** estimates a low, median, and high fee range and indicates whether an offer is below, within, or above that range.

### 2.2 Team & Responsibilities

| Team Member | Student ID | Role | Main Responsibilities & Deliverables |
|---|---:|---|---|
| **Mostafa Abdelhamed** | `240101077` | **Team Lead — Caregiver Matching and Ranking** | Lead project coordination and own caregiver matching/ranking: preprocessing & feature pipeline, rule baseline, XGBoost `rank:ndcg` model (`matching-ranker-v1.0.0`), TreeSHAP EN/AR reasons, evaluation (`NDCG@5`, `P@1`), versioned artifacts, FastAPI service (`ai-services/caregiver-matching/`), and integration docs. |
| **Nayra Ahmed** | `240103182` | **Care-History Handoff Summary** | Own the handoff-summary pipeline: retrieval, direct-identifier redaction, LLM generation, structured-output validation (`not recorded` + source-note-ID verification), completeness/faithfulness evaluation, prompts/schemas, and API service. *(Currently served by the backend's grounded extractive pipeline until a dedicated handoff service branch is delivered.)* |
| **Omar Nasr** | `240102682` | **Fee Recommendation** | Own fee recommendation: feature engineering, area-median baseline, LightGBM quantile regression with conformal calibration (`fee_model_v1.joblib`), SHAP pricing drivers, MAE & coverage evaluation, versioned artifacts, FastAPI service (`ai-services/fee-recommendation/`), and integration docs. |
| **Momen Ayman** | `240100371` | **Platform Development — Front End, Back End, Database & Docker** | Work with Steven on the complete platform foundation: bilingual React/Tailwind frontend, FastAPI backend, PostgreSQL schema/migrations, Redis/MinIO security, Docker Compose orchestration, AI/ML integration, tests & benchmarks. |
| **Steven Wael** | `240102586` | **Platform Development — Front End, Back End, Database & Docker** | Work with Momen on the complete platform foundation: bilingual React/Tailwind frontend, system/business logic, database design and integration, Docker configuration, and end-to-end testing & documentation. |

### 2.3 Product Scope Boundaries

- **Core Platform Features (Implemented):** Authentication & RBAC; caregiver profiles & admin verification workflow; consent-gated care files & medication schedules; care requests & verified caregiver directory; offers, atomic booking management & in-app messaging; visit logging & chronological care-history timeline; post-completion ratings; bilingual notifications; admin verification, moderation, KPIs & ML monitoring console.
- **Stretch Features Included:** Non-diagnostic bilingual red-flag awareness tagging in visit notes (`backend/app/services/red_flag_service.py`).
- **Out of Scope for MVP:** Real payment processing; automatic verification against official Egyptian syndicate or civil registries; medical diagnosis, treatment advice, or emergency response; native mobile applications (web app is responsive/mobile-first).

### 2.4 AI/ML Workstream Summary & Evaluation Metrics (Synthetic Data)

| Workstream | Location | Learned Model & Version | Synthetic Test Evaluation (See Service Docs) | Reconciled Runtime Pins (Python 3.12) |
|---|---|---|---|---|
| **Caregiver Matching** | [ai-services/caregiver-matching/](ai-services/caregiver-matching/README.md) | XGBoost `rank:ndcg` (`matching-ranker-v1.0.0`) + TreeSHAP | **NDCG@5: `0.934`**, **P@1: `0.871`** (vs. `0.682` equal-weight rule; `0.940` platform rule; `0.946` synthetic ceiling) — see [evaluation_report.md](ai-services/caregiver-matching/docs/evaluation_report.md) | `xgboost-cpu==3.5.0`, `numpy==2.1.3`, `pandas==2.3.3`, `fastapi==0.115.14`, `uvicorn==0.34.3`, `pydantic==2.10.6` |
| **Fee Recommendation** | [ai-services/fee-recommendation/](ai-services/fee-recommendation/README.md) | LightGBM Quantile (10/50/90) + Split Conformal Calibration (`1.0.0`) + SHAP | **Median MAE: `39.3 EGP`** (vs. `95.5 EGP` area-median baseline), **5.1% avg error**, **80.4% coverage** (80% target, ~126 EGP avg width) | `lightgbm==4.6.0`, `scikit-learn==1.6.1`, `shap==0.54.1`, `joblib==1.6.0`, `numpy==2.1.3`, `pandas==2.3.3`, `fastapi==0.115.14`, `uvicorn==0.34.3`, `pydantic==2.10.6` |
| **Care-History Handoff** | [backend/app/services/ml_handoff_service.py](backend/app/services/ml_handoff_service.py) | Grounded Extractive Synthesizer (`handoff-extractive-grounded-v1.0.0`) + PII Redactor + Source-ID Validator | **100% `valid_source_reference_rate`** (`1.0`), **0 ungrounded source IDs** (hallucinated IDs stripped deterministically in unit & integration tests) | Built into `backend` (`python:3.12-slim`) |

### 2.5 Canonical Dataset Package (`datasets/`)

The team's canonical synthetic dataset package (**v1.0.0**, seed `20261218`) is packaged once under `datasets/` (removing duplicate CSVs from both model services) with its full data card preserved at [datasets/README.md](datasets/README.md), schema dictionary at [datasets/metadata/schema_dictionary.json](datasets/metadata/schema_dictionary.json), QA report at [datasets/metadata/qa_report.json](datasets/metadata/qa_report.json), data card JSON at [datasets/metadata/data_card.json](datasets/metadata/data_card.json), generator at [datasets/scripts/generate_dataset.py](datasets/scripts/generate_dataset.py), validator at [datasets/scripts/validate_dataset.py](datasets/scripts/validate_dataset.py), and exact LF SHA-256 checksums at [datasets/metadata/checksums.json](datasets/metadata/checksums.json) (and cross-recorded in both model metadata files for full artifact reproducibility):

- `datasets/matching/`: `caregivers.csv` (300), `care_requests.csv` (1,000), `matching_pairs.csv` (10,000)
- `datasets/handoff/`: `care_files.csv` (250), `visit_notes.csv` (2,500), `medication_records.csv` (750), `handoff_evaluations.csv` (250)
- `datasets/fee_recommendation/`: `fee_requests.csv` (5,000), `area_pricing.csv` (100), `caregiver_pricing_history.csv` (1,000)

> **Note on `fee_requests.csv` reconciliation:** The copy previously inside `feature/fee-recommendation` differed from `Datasets` v1.0.0 only in numeric text formatting on 307 rows (`int` vs `.0`) with identical numeric values. Only the canonical `datasets/fee_recommendation/fee_requests.csv` copy is kept, with its exact SHA-256 (`0ad52d87fc7e4136c744219585a683fbf593143936953deda2b6591d2b74c77c`) recorded in `ai-services/fee-recommendation/artifacts/fee_model_v1_metadata.json`.

---

## 3. Integrated System Architecture & Repository Layout

Every browser request flows strictly to the FastAPI platform API (`/api/v1/*` via `VITE_API_BASE_URL`). The browser never receives database credentials, private S3 root credentials, `ML_INTERNAL_API_KEY`, internal microservice hostnames, or external LLM keys.

```mermaid
flowchart TB
    subgraph Client["Presentation Layer (React 19 + TanStack Start + Tailwind v4 · Arabic RTL & English LTR)"]
        FE["kinly-frontend (Nitro SSR :3000 / dev :8080)<br/>Landing · Family · Caregiver · Admin Routes"]
    end

    subgraph Platform["Trusted Platform Boundary (kinly-backend · FastAPI :8000)"]
        MW["Middleware: Request-ID · OWASP Headers · CORS · Redis Lua Rate Limiter"]
        AUTH["Auth & Access Engine: Argon2id · JWT + JTI Denylist · Refresh Rotation · Section 4.5 RBAC & Time-Limited Grants"]
        CORE["Marketplace & Care Record APIs (60 OpenAPI Routes)"]
        MLGW["AI/ML Gateway: Matching · Fee · 5-Stage PII-Redacted Handoff"]
    end

    subgraph Infra["Persistence & Private Storage (kinly_net)"]
        PG[("PostgreSQL 16 (:5432)<br/>22 Tables · GIN & Overlap Indexes")]
        RD[("Redis 7 (:6379)<br/>Rate Limits · Revoked JTIs")]
        S3[("Private Chainguard MinIO (:9000)<br/>Verification ID Images Only · 300s Admin URLs")]
    end

    subgraph AI["Internal AI Microservices (X-Internal-API-Key Required)"]
        MATCH["kinly-matching (:8001)<br/>XGBoost 3.5.0 + TreeSHAP"]
        FEE["kinly-fee (:8003)<br/>LightGBM 4.6.0 CQR + SHAP 0.54.1"]
    end

    FE -->|/api/v1/*| MW
    MW --> AUTH --> CORE & MLGW
    CORE --> PG & RD & S3
    MLGW --> PG
    MLGW -->|X-Internal-API-Key| MATCH & FEE
```

### 3.1 Repository Structure

```text
Kinly/
├── README.md                                  # Unified project README, architecture & verified report
├── LICENSE                                    # Repository license
├── .gitattributes / .gitignore / .dockerignore
├── .env.example                               # Full environment template (public + internal ML settings)
├── alembic.ini                                # Alembic configuration -> database/migrations
├── docker-compose.yml                         # 7-service orchestration (postgres, redis, minio, matching, fee, backend, frontend)
├── frontend/                                  # Official React 19 + TanStack Start + Tailwind v4 client (from feature/frontend)
│   ├── README.md / integration.md             # Frontend runbook & 18-point backend integration guide
│   ├── Dockerfile                             # Multi-stage Node 22-slim -> Nitro SSR server (.output/server/index.mjs)
│   ├── public/images/                         # Editorial homepage & verification artwork
│   └── src/                                   # routes/, components/, lib/ (api, auth, i18n, ar, types, vocab), assets/, test/
├── backend/                                   # FastAPI platform API (Python 3.12, Gunicorn/Uvicorn)
│   ├── Dockerfile                             # Multi-stage non-root image (copies backend/, database/, datasets/)
│   ├── pyproject.toml                         # Dependencies, Ruff, Pytest, greenlet coverage
│   ├── app/                                   # core/, db/models/, schemas/, services/, api/v1/
│   ├── tests/
│   │   ├── unit/                              # 13 unit tests
│   │   └── integration/                       # 11 integration, security, E2E & Step 8/9 contract tests
│   └── benchmarks/run_benchmark.py            # Async concurrent load & latency benchmark harness
├── ai-services/
│   ├── caregiver-matching/                    # XGBoost v1 ranker (Mostafa) — src/, artifacts/, tests/, notebooks/, docs/
│   ├── handoff-summary/                       # Grounded bilingual LLM handoff service (Nayra) — src/kinly_handoff/, test_handoff.py, Dockerfile
│   └── fee-recommendation/                    # LightGBM CQR v1 fee model (Omar) — src/, artifacts/, tests/, notebooks/, docs/
├── datasets/                                  # Single canonical synthetic dataset package v1.1.0
│   ├── README.md                              # Preserved Datasets v1.0.0 data card
│   ├── matching/ · handoff/ · fee_recommendation/
│   ├── metadata/                              # schema_dictionary.json, checksums.json, data_card.json, qa_report.json, generation_notes.md
│   └── scripts/                               # generate_dataset.py, validate_dataset.py
├── database/
│   ├── migrations/versions/
│   │   ├── 331bec084e5a_initial_kinly_schema.py             # 22-table initial schema
│   │   └── 9b4e2f1c7a10_integration_booking_and_ml_modes.py # booking.agreed_schedule, overlap index, external_rule_fallback check
│   └── seeds/
│       ├── seed_demo.py                       # Idempotent synthetic demo accounts & sample records
│       └── seed_from_datasets.py              # Defaults to packaged local datasets/ (no git required in Docker)
├── docker/                                    # postgres/init.sql, backend/entrypoint.sh
└── docs/                                      # architecture.md, integration-guide.md, api-contracts/{matching,handoff,fee}.json
```

---

## 4. Integration Contract & Business-Flow Fixes Applied on `integration`

The following integration bugs and contract mismatches between the previously standalone branches were fixed and verified before any real booking can occur:

1. **Packaged Local Seeding & Canonical Data Integrity (Step 2):**
   - `database/seeds/seed_from_datasets.py` now defaults `--data-dir` to packaged `datasets/` (copied into `/app/datasets` in `backend/Dockerfile`) rather than calling `git show origin/Datasets`, which previously failed inside the container where neither `.git` nor `git` is installed.
   - Duplicate CSVs in `ai-services/caregiver-matching/data/` and `ai-services/fee-recommendation/data/` were removed (keeping only unique `expert_labelling_sheet.csv`), and exact SHA-256 hashes of every canonical data file are recorded in `datasets/metadata/checksums.json` and both model metadata JSONs.
2. **Matching Service Contract & Honest Mode Reporting (Step 3):**
   - Moved `caregiver-matching/` -> `ai-services/caregiver-matching/`.
   - Fixed `backend/app/services/ml_matching_service.py` so `eligible_count` returns the service's **full pre-truncation eligible count** instead of `len(results)` after `top_n`.
   - Matching service now returns `source_mode` (`"learned_model"` or `"rule_fallback"`) on every 200 response (including empty-eligible and degraded fallback paths) and `/health`; the backend maps `"learned_model"` -> `"external_service"`, `"rule_fallback"` -> `"external_rule_fallback"`, and HTTP/network failures -> `"baseline_fallback"` with explicit `fallback_reason`.
3. **Fee Service Auth, Schema Mapping, `flexible` Shift, `notes` & Version Reconciliation (Step 4):**
   - Added constant-time `X-Internal-API-Key` validation (`ML_INTERNAL_API_KEY`) to `ai-services/fee-recommendation/src/app.py` (`/price` and `/model-info`), enforced in Compose (`ALLOW_UNAUTHENTICATED=0`).
   - Explicitly mapped backend `compared_amount_egp` -> fee service `proposed_rate` and forwarded omitted caregiver fields as `None` so the fee service applies its own training defaults and returns explicit assumption `notes`.
   - Added native `shift_type="flexible"` support in `ai-services/fee-recommendation/src/fee_predictor.py` (averaging `day` and `night` LightGBM quantile predictions + averaged SHAP drivers + explicit assumption note) instead of returning `422` and silently triggering fallback.
   - Passed `notes` through backend `PriceResponse` and displayed them in the React UI.
   - Reconciled Python `3.12` + ML dependency pins across both services' `Dockerfile`, `requirements.txt`, and metadata JSONs (`lightgbm==4.6.0`, `scikit-learn==1.6.1`, `numpy==2.1.3`, `shap==0.54.1`, `joblib==1.6.0`, `xgboost-cpu==3.5.0`, `pandas==2.3.3`), rebuilt both images, and verified artifact loading and full pytest execution inside both containers.
4. **Booking & Access-Control Business-Flow Fixes (Step 8):**
   - **Offer Schedule Preserved:** Accepting an offer now persists `offer.proposed_schedule` onto `booking.agreed_schedule` (migration `9b4e2f1c7a10`) instead of discarding it.
   - **Future-Dated Access Deferred:** Accepting an offer for a future-dated request (`care_request.start_date > today`) now sets both `booking.start_at` and `care_file_access_grants.starts_at` to `start_date` (`00:00:00 UTC`), so the caregiver receives `403 Forbidden` on the care file until the booking window actually opens (`access_starts_at` returned in `BookingAcceptResponse`).
   - **Cross-Request Caregiver Overlap Blocked:** `accept_offer` now acquires row-level `SELECT ... FOR UPDATE` locks on both `CareRequest` and `CaregiverProfile` and rejects any overlapping active (`confirmed`/`in_progress`) booking for the same caregiver across different requests with `409 Conflict` (`caregiver_schedule_conflict`), backed by composite index `ix_bookings_caregiver_window`.

---

## 5. Backend Implementation, Database, Security & Performance Report (from `feature/app`, updated for `integration`)

### 5.1 Database Architecture (PostgreSQL 16 — 22 Tables, 2 Alembic Migrations)

All 22 application tables use **UUID primary keys**, UTC **`TIMESTAMPTZ`**, strict database-level **`CHECK` constraints**, referential integrity foreign keys, GIN indexes on array columns (`specialties`, `available_days`, `languages`, `required_skills`), overlap index `ix_bookings_caregiver_window`, and indexed `external_ref` columns (`CG0001`, `HCF0001`, `MR00001`, `VN00001`, `MED00001`, `AP001`) aligned 1:1 with `datasets/`.

```mermaid
erDiagram
    users ||--o| caregiver_profiles : "has profile (if caregiver)"
    users ||--o{ refresh_tokens : "owns sessions"
    users ||--o{ care_files : "owns (family)"
    users ||--o{ notifications : "receives"
    users ||--o{ audit_logs : "actor"
    caregiver_profiles ||--o{ verification_documents : "uploads private IDs"
    care_files ||--o{ medications : "has schedule"
    care_files ||--o{ care_requests : "publishes"
    care_files ||--o{ care_file_access_grants : "authorises caregiver"
    care_files ||--o{ visit_notes : "accumulates history"
    care_files ||--o{ handoff_summaries : "generates"
    care_requests ||--o{ care_request_invitations : "invites"
    care_requests ||--o{ offers : "receives"
    care_requests ||--o| bookings : "matches into"
    care_requests ||--o{ match_feedback : "logs ranker actions"
    offers ||--o| bookings : "accepted into"
    bookings ||--o{ care_file_access_grants : "binds time-limited access"
    bookings ||--o{ visit_notes : "logs visits"
    bookings ||--o| ratings : "rated once after completion"
    conversations ||--o{ messages : "contains"
    caregiver_profiles ||--o{ conversations : "participates"
    users ||--o{ conversations : "participates (family)"
```

| # | Table | Purpose & Key Constraints | `datasets/` Alignment |
|---|---|---|---|
| 1 | `users` | Accounts (`family`, `caregiver`, `admin`), Argon2id `password_hash`, `language` (`ar`/`en`), verification & suspension state | `external_ref` |
| 2 | `refresh_tokens` | SHA-256 hashed rotating refresh tokens grouped by `token_family_id` for replay detection | — |
| 3 | `caregiver_profiles` | Area/governorate/tier, experience, `ARRAY(TEXT)` skills/certs/days/shifts/languages, `hourly_fee_egp`, `verification_status`, rating stats | `matching/caregivers.csv` |
| 4 | `verification_documents` | Private S3 `storage_key`, MIME/size/SHA-256, `document_type` (`syndicate_id`/`national_id`), reviewer metadata & `purged_at`. **Zero readable National IDs.** | — |
| 5 | `care_files` | Patient pseudonym, age band, conditions, mobility, complexity, language, area, mandatory `CHECK (consent_flag = true)` + `consent_recorded_at` | `handoff/care_files.csv` |
| 6 | `medications` | Name, dose, schedule, `status` (`active`/`changed`/`discontinued`), `effective_date`, optional FK to `visit_notes.id` | `handoff/medication_records.csv` |
| 7 | `care_file_access_grants` | Explicit time-limited case-based grants (`starts_at`, `expires_at`, `revoked_at`, optional `booking_id`) | — |
| 8 | `care_requests` | Dates, requested days/shift/hours, `required_skills[]`, `max_distance_km`, `budget_egp` (EGP/shift), urgency, status | `matching/care_requests.csv` |
| 9 | `care_request_invitations` | Family invitations to verified caregivers (`UNIQUE (request_id, caregiver_id)`) | — |
| 10 | `offers` | Caregiver rate (EGP/shift), `proposed_schedule`, message, live `fee_signal` (`below`/`within`/`above`), status (`UNIQUE (request_id, caregiver_id)`) | — |
| 11 | `bookings` | Confirmed case binding `UNIQUE request_id` & `UNIQUE offer_id`, time window, `agreed_rate_egp`, `agreed_schedule`, `ix_bookings_caregiver_window`, status | — |
| 12 | `visit_notes` | Visit timestamp, `event_type`, `status_tag`, bilingual `free_text`, `tasks_completed[]`, `medications_given` JSONB, `vitals` JSONB, non-diagnostic `red_flags[]` | `handoff/visit_notes.csv` |
| 13 | `handoff_summaries` | Persisted validated handoff `output_json` JSONB, `source_note_ids[]`, `valid_source_reference_rate`, `pii_redactions_count`, `model_version`, `disclaimer` | `handoff/handoff_evaluations.csv` |
| 14 | `ratings` | Post-completion 1–5 family review (`UNIQUE booking_id`) | — |
| 15 | `match_feedback` | Ranker feedback loop (`shown`, `viewed`, `invited`, `accepted`, `declined`), `shown_rank`, `predicted_score`, `model_version` | `matching/matching_pairs.csv` |
| 16–18 | `conversations`, `messages`, `notifications` | Scoped family–caregiver chat with read receipts and bilingual EN/AR in-app notifications | — |
| 19–22 | `audit_logs`, `moderation_reports`, `ml_invocation_logs`, `area_pricing_baselines` | Immutable non-PHI audit trail, dispute moderation, ML telemetry (`external_service`/`external_rule_fallback`/`external_llm`/`baseline_fallback`), quarterly area baselines | `fee_recommendation/area_pricing.csv` |

### 5.2 Security, Privacy & Enforced Section 4.5 Access Matrix

Enforced centrally in `backend/app/services/access_service.py` and `backend/app/api/deps.py`:

| Resource | Family | Caregiver | Platform Admin | Audit Logged? |
|---|---|---|---|---|
| **Care file & medications** | Full CRUD (**own files only**) | **Read-only**, strictly when `verified` AND holding an active (`starts_at <= now < expires_at`), non-revoked `CareFileAccessGrant` | **No access by default (`403 Forbidden`)** | Yes (allowed & denied) |
| **Visit notes & care history** | Read (**own care files only**) | **Read & Write**, strictly when assigned to active booking with valid `CareFileAccessGrant` | **No access by default (`403 Forbidden`)** | Yes (allowed & denied) |
| **Caregiver profile** | Read (**admin-verified only**; unverified/rejected return `404`) | Own profile (Read & Update) | Read all | — |
| **Verification documents** | **None (`403 Forbidden`)**; sees Verified badge only | Upload own images & view own metadata | Review via **300s presigned URLs** + decision + auto-purge (`410 Gone` after final decision) | Yes |
| **Care requests** | Own requests (CRUD & invite) | Open or invited requests (**verified caregivers only**; unverified -> `403`) | Moderation access | Yes |
| **Handoff summary** | Generate & Read (**own care files**) | Generate & Read (**authorised cases only**) | **None (`403 Forbidden`)** | Yes (allowed & denied) |

Additional controls: **Argon2id** password hashing (`64 MiB`, `time_cost=2`), short-lived JWT access tokens + Redis JTI logout revocation, SHA-256 rotating refresh tokens with family-wide replay revocation, magic-byte image validation (JPEG/PNG/WEBP only; rejects SVG/EXE), EN/AR PII & Arabic-Indic digit redaction prior to external LLM handoff calls, atomic Redis Lua rate limiting (`120/min` default, `15/min` auth, `30/min` AI), OWASP security headers, and Egypt PDPL (Law No. 151/2020) privacy notice & user data export (`/api/v1/privacy/*`).

### 5.3 Public REST API Surface (60 OpenAPI Routes under `/api/v1`)

- **Health & Observability:** `GET /health`, `GET /ready`, `GET /metrics`
- **Auth:** `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `POST /auth/verify-contact`, `GET /auth/me`, `PATCH /auth/me`
- **Caregivers & Verification:** `GET|PUT /caregivers/me`, `POST|GET /caregivers/me/documents`, `GET /caregivers`, `GET /caregivers/{id}`, `GET /caregivers/{id}/ratings`
- **Care Files, Medications & Grants:** `POST|GET /care-files`, `GET|PUT|DELETE /care-files/{id}`, `POST|GET|PUT|DELETE /care-files/{id}/medications`, `GET|POST /care-files/{id}/access`, `POST /care-files/{id}/access/{grant_id}/revoke`
- **Requests, Invitations, Offers & Bookings:** `POST|GET|PATCH /requests`, `POST /requests/{id}/invitations`, `GET /invitations`, `POST|GET /requests/{id}/offers`, `POST /offers/{id}/{accept,decline,withdraw}`, `GET /bookings`, `GET /bookings/{id}`, `POST /bookings/{id}/{start,complete,cancel}`, `POST /bookings/{id}/visits`, `GET /care-files/{id}/history`, `POST /bookings/{id}/rating`
- **Messaging, Notifications, Reports & Privacy:** `/conversations`, `/conversations/{id}/messages`, `/conversations/{id}/read`, `/notifications`, `/reports`, `GET /privacy/notice`, `GET /privacy/my-data`
- **Admin Console:** `/admin/verifications`, `/admin/verifications/documents/{id}/signed-url`, `/admin/verifications/{caregiver_id}/decision`, `/admin/reports`, `/admin/users/{id}/{suspend,unsuspend}`, `/admin/stats`, `/admin/ml-monitoring`, `/admin/audit-logs`
- **AI/ML Gateway:** `POST /match`, `POST /match/feedback`, `POST /price`, `POST /handoff/{care_file_id}`, `GET /care-files/{care_file_id}/handoffs`

> Detailed public vs. internal contract specs live in [docs/integration-guide.md](docs/integration-guide.md), [docs/api-contracts/matching.json](docs/api-contracts/matching.json), [docs/api-contracts/fee.json](docs/api-contracts/fee.json), and [docs/api-contracts/handoff.json](docs/api-contracts/handoff.json).

---

## 6. Verification & Performance Evidence (Step 9)

### 6.1 Automated Test & Static-Analysis Summary (Corrected Test Breakdown)

> **Correction from `feature/app`:** The `feature/app` README previously mislabeled the total backend test count (`22`) as "22 integration". The exact breakdown on `feature/app` was **13 unit + 9 integration = 22 total**. On `integration`, two new integration tests were added for Step 8 booking fixes and Step 3/4 ML gateway contract paths, bringing the verified backend suite to **13 unit + 11 integration = 24 total tests**, alongside the standalone microservice test suites and dataset validator below.

| Suite / Check | Scope & Environment | Command | Verified Result |
|---|---|---|---|
| **Backend Static Lint (`ruff`)** | `E, F, I, UP, B, SIM, S` rulesets across `app`, `tests`, `benchmarks` | `ruff check app tests benchmarks` | **0 errors** |
| **Backend Unit Tests** | `backend/tests/unit/` (security, PII redactor, handoff validator, storage magic-bytes, red flags, vocabularies) | `pytest tests/unit` | **13 / 13 PASSED** |
| **Backend Integration, Security & E2E Tests** | `backend/tests/integration/` against live Docker PostgreSQL 16 (`kinly_test`) + Redis 7 + MinIO (Section 4.5 matrix, replay attack, rate limit 429, MinIO presigned/purge, concurrency lock, Step 8 booking fixes, Step 3/4 ML contract paths) | `pytest -v --cov=app --cov-report=term-missing` | **11 / 11 PASSED** (**24 / 24 total**, **88% statement coverage** across 3,416 statements: `ml_fee_service.py` 96%, `ml_matching_service.py` 95%, `admin.py` 94%, `access_service.py` 92%, `auth.py` 91%) |
| **Matching Microservice Tests** | `ai-services/caregiver-matching/tests/test_matching.py` inside Python 3.12 `kinly-matching` container against canonical `datasets/matching/` | `pytest -v tests` (in `kinly-matching`) | **15 PASSED, 1 skipped** (`test_shap_matches_shap_library` optional dev extra; includes feature reproduction, auth, full `eligible_count`, `source_mode`, missing-artifact fallback & model tamper rejection) |
| **Fee Microservice Tests** | `ai-services/fee-recommendation/tests/test_api.py` inside Python 3.12 `kinly-fee` container | `pytest -v tests` (in `kinly-fee`) | **18 / 18 PASSED** (includes `X-Internal-API-Key` enforcement, `flexible` shift midpoint + note, `below`/`within`/`above` signals, omitted caregiver defaults) |
| **Handoff Microservice Tests** | `ai-services/handoff-summary/test_handoff.py` (`kinly-handoff` v0.1.0 against `datasets/` v1.1.0 schema & fake provider) | `PYTHONPATH=ai-services/handoff-summary/src pytest -q ai-services/handoff-summary/test_handoff.py` | **69 / 69 PASSED** (PII redaction, grounding, source-ID validation, bilingual Arabic/English translation checks, consent & dataset v1.1.0 checks) |
| **Dataset Integrity Validator** | `datasets/scripts/validate_dataset.py` over canonical `datasets/` | `python /datasets/scripts/validate_dataset.py` | **PASS** (all 8 FK, 10-candidates-per-request, interval-order, and split checks) |
| **Alembic Migration Round-Trip** | `alembic downgrade 331bec084e5a && alembic upgrade head` inside `kinly-backend` | Verified on live `kinly-postgres` | **PASS** (`9b4e2f1c7a10 (head)`) |
| **Container Seeding Without Git** | `seed_demo.py` & `seed_from_datasets.py` inside `kinly-backend` (confirmed `git` not installed) | `docker exec kinly-backend python /app/database/seeds/...` | **PASS** (idempotent) |
| **Frontend Lint, Types, Tests & Build** | `oxlint`, `tsc --noEmit`, `vitest run`, `vite build` (TanStack Start + Nitro SSR) & `node:22-slim` Docker image | `cd frontend && npm run lint && npx tsc --noEmit && npm test && npm run build` | **PASS** (0 `oxlint` warnings/errors across 98 files, 0 TS errors, 1/1 `vitest` passed, SSR `200 OK` on `/`, `/login`, `/register`) |
| **Frontend–Backend Contract & Live Checklist** | Automated audit of all 71 frontend API call sites + all 18 items in [frontend/integration.md](frontend/integration.md) Section 11 | Audited vs live `/openapi.json` + live HTTP/CORS run | **PASS** (60/60 unique routes matched, **18 / 18** checklist items passed incl. CORS `:8080`/`:3000`, refresh rotation, multipart PNG upload, browser-reachable signed URL, AR/EN RBAC `403`, logout JTI revocation) |

### 6.2 Live Full-Stack Path Verification Matrix (Every Path Proven Separately)

All 8 runtime paths below were verified live against the running 7-container Docker Compose stack:

| Path | Test Scenario | Verified Observed Behavior |
|---|---|---|
| **A. Direct ML Service Auth** | Calls to `matching:8001` & `fee:8003` (`/model-info`, `/price`) with missing key, wrong key, and valid `X-Internal-API-Key` | Missing key -> **`401`**, wrong key -> **`401`**, valid key -> **`200`** with `source_mode: "learned_model"` on both services (`matching-ranker-v1.0.0` and `1.0.0`). |
| **B. External Matching (XGBoost Learned Model)** | `POST /api/v1/match` with `top_n=2` in `en` and `ar` via live backend | `200 OK`, `source_mode: "external_service"`, `model_version: "matching-ranker-v1.0.0"`, `fallback_reason: null`, returned `2` items while preserving **`eligible_count: 12`** (pre-truncation), TreeSHAP reasons returned in EN (`"Covers 3 of 3 required skills"`) and AR (`"يغطي 3 من أصل 3 مهارات مطلوبة"`). |
| **C. External Fee (LightGBM CQR Learned Model)** | `POST /api/v1/price` with `offer_rate_egp=200` / `4000`, omitted caregiver fields, and `shift_type="flexible"` | `200 OK`, `source_mode: "external_service"`, `model_version: "1.0.0"`, `fallback_reason: null`; range `[631, 701, 734] EGP`, signals accurately mapped via `proposed_rate` (`below` / `above`), 3 SHAP drivers, omitted caregiver assumption `notes` passed through; `shift_type="flexible"` returned `200` (`[962, 1054, 1107] EGP`) with explicit midpoint assumption note (zero `422` fallback). |
| **D. Handoff Extractive Fallback** | `POST /api/v1/handoff/{care_file_id}` (`language="ar"`) with `HANDOFF_SERVICE_URL=""` | `200 OK`, `source_mode: "baseline_fallback"`, `model_version: "handoff-extractive-grounded-v1.0.0"`, `valid_source_reference_rate: 1.0`, valid source IDs cited, mandatory non-medical-advice disclaimer present. |
| **E. Matching Service Internal Rule Fallback** | Backend pointed at a `kinly-matching` container started with `ARTIFACT_DIR=/nonexistent` | Service `/health` reported `status: "degraded"`, `source_mode: "rule_fallback"`; backend `POST /api/v1/match` returned `200 OK` with **`source_mode: "external_rule_fallback"`** (NOT mislabeled `"external_service"`), `model_version: "matching-rule-fallback-v1.0.0"`, `eligible_count: 12`, and explicit `fallback_reason`. |
| **F. Downstream Failure Path (Auth Mismatch -> Honest Fallback)** | Backend invoked against live `matching:8001` & `fee:8003` with mismatched `ML_INTERNAL_API_KEY` | Both `POST /api/v1/match` and `POST /api/v1/price` caught downstream `HTTP 401`, fell back cleanly to `source_mode: "baseline_fallback"` with explicit `fallback_reason` (`External ... HTTP 401: {"detail":"missing or invalid X-Internal-API-Key"}`), and `/api/v1/admin/ml-monitoring` accurately tracked separate `external_learned_count`, `external_rule_fallback_count`, `baseline_fallback_count`, and `error_rate`. |
| **G. Pure Baseline Mode** | Backend started with `MATCHING_SERVICE_URL=""` & `FEE_SERVICE_URL=""` | Both endpoints ran local deterministic baselines cleanly (`matching-rule-baseline-v1.0.0` & `fee-baseline-v1.0.0`), `source_mode: "baseline_fallback"`, `fallback_reason: null`, `error_rate` unchanged. |
| **H. Frontend SPA & Proxy Isolation** | `GET /` and `POST /api/v1/auth/login` + `/api/v1/match` through `kinly-frontend` (`:3000`) | React SPA served (`200`), Nginx `/api/` proxy routed to backend learned XGBoost matching (`source_mode: "external_service"`), and compiled JS bundle contained **zero** references to `ML_INTERNAL_API_KEY`, `http://matching:8001`, or `http://fee:8003`. |

### 6.3 Live 7-Container Footprint & Backend Load Benchmark

#### Container Resource Footprint (`docker stats --no-stream` on `integration`)

| Container | Image Size | CPU % (Idle) | Memory Usage |
|---|---:|---:|---:|
| `kinly-frontend` | `74 MB` | 0.00% | **14.36 MiB** |
| `kinly-backend` | `399 MB` | 0.23% | **254.1 MiB** |
| `kinly-matching` | `636 MB` | 0.13% | **86.81 MiB** |
| `kinly-fee` | `707 MB` | 0.12% | **139.6 MiB** |
| `kinly-postgres` | `postgres:16-alpine` | 0.19% | **63.39 MiB** |
| `kinly-redis` | `redis:7-alpine` | 0.34% | **5.81 MiB** |
| `kinly-minio` | `cgr.dev/chainguard/minio:latest` | 0.00% | **64.08 MiB** |
| **Total (7 Containers)** | — | **< 1% idle** | **628.1 MiB** |

#### Backend Concurrent Load Benchmark (570 requests, baseline mode, measured via `backend/benchmarks/run_benchmark.py`)

| Endpoint | Concurrency | Requests | Errors | Throughput (RPS) | p50 (ms) | p95 (ms) | p99 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| `GET /health` | 20 | 100 | **0** | 232.2 | 60.4 | 188.1 | 266.8 |
| `GET /ready` (PG + Redis + MinIO) | 10 | 40 | **0** | 146.9 | 28.3 | 260.9 | 270.7 |
| `POST /api/v1/auth/login` (Argon2id 64 MiB) | 4 | 20 | **0** | 14.5 | 269.6 | 317.6 | 320.0 |
| `GET /api/v1/caregivers` (Verified + GIN filter) | 16 | 80 | **0** | 198.0 | 67.3 | 168.2 | 185.0 |
| `GET /api/v1/care-files/{id}` (RBAC + Audit Write) | 16 | 80 | **0** | 146.3 | 82.7 | 222.0 | 249.6 |
| `GET /api/v1/care-files/{id}/history` | 12 | 60 | **0** | 163.1 | 62.4 | 106.1 | 127.3 |
| `POST /api/v1/match` (Baseline) | 10 | 50 | **0** | 104.2 | 72.9 | 203.5 | 212.3 |
| `POST /api/v1/price` (Baseline) | 12 | 60 | **0** | 175.9 | 67.3 | 102.4 | 113.6 |
| `POST /api/v1/handoff/{id}` (Extractive) | 8 | 40 | **0** | 161.4 | 47.2 | 75.6 | 88.9 |
| `GET /api/v1/admin/stats` | 8 | 40 | **0** | 198.6 | 35.4 | 66.8 | 71.0 |

*(PostgreSQL filtered caregiver query `EXPLAIN ANALYZE`: `0.128 ms`; `0.00%` error rate across all 570 requests.)*

---

## 7. Synthetic Showcase Accounts & Local Verification Commands

Seeded automatically on non-production startup by **`database/seeds/seed_showcase.py`** (15 synthetic accounts: **5 families, 5 caregivers, 5 admins**; shared password: `KinlyDemo2026!`). See **[docs/demo-showcase.md](docs/demo-showcase.md)** for the complete 15-account table and 7-scene live demo script:

| Role | Accounts (`Password: KinlyDemo2026!`) | Highlights |
|---|---|---|
| **Families (5)** | `family1@kinly.demo` .. `family5@kinly.demo` | `family1` (Nasr City `SHOW-REQ01`, 3 meds, 3 EN/AR notes), `family2` (future `flexible` `SHOW-REQ02`), `family3` (active booking & Arabic chat), `family4` (completed booking ready to rate), `family5` (fresh family) |
| **Caregivers (5)** | `caregiver1@kinly.demo` .. `caregiver5@kinly.demo` | `caregiver1` (Nurse Mona, #1 XGBoost match `0.998`), `caregiver2` (Nurse Ahmed, #2 match, active booking), `caregiver3` (Mariam, pending offer on `SHOW-REQ01`), `caregiver4` (`pending` with 2 MinIO docs), `caregiver5` (`resubmission_required`) |
| **Admins (5)** | `admin1@kinly.demo` .. `admin5@kinly.demo` | Verification queue (`caregiver4` 300s presigned docs), open moderation report, immutable audit logs, ML monitoring |

### Running Tests Locally

```bash
# Backend lint + 24-test unit/integration suite (requires Postgres `kinly_test`, Redis, MinIO running)
cd backend && ruff check app tests benchmarks && pytest -v --cov=app --cov-report=term-missing

# Caregiver matching service tests (Python 3.12 + requirements-dev.txt)
cd ai-services/caregiver-matching && pytest -v tests

# Fee recommendation service tests (Python 3.12 + requirements-dev.txt)
cd ai-services/fee-recommendation && pytest -v tests

# Dataset integrity validation
python datasets/scripts/validate_dataset.py

# Frontend lint, tests, dev server (http://localhost:8080) & production build (see frontend/README.md)
cd frontend && npm install && npm run lint && npm test && npm run build
```

---

## 8. Responsible AI, Privacy & Honest Limitations

- **Synthetic Data Only:** All models (`matching-ranker-v1.0.0`, `fee_model_v1.joblib`), baselines, and seeded records are derived from synthetic MVP data ([datasets/README.md](datasets/README.md)) and do not demonstrate proven real-world clinical or Egyptian market performance.
- **Decision Support Only:** Matching scores (`0–1` expected relevance grade / 3, **not** a probability of a good match), fee ranges (EGP per shift, guidance only), visit red-flag tags, and handoff summaries assist human judgment and never replace medical advice, emergency services, or direct caregiver handover.
- **No Automated Registry Verification or Payments:** Caregiver verification is manual admin inspection of private short-lived ID image URLs (auto-purged on final decision); fee settlement occurs outside Kinly.
- **Legal Review:** While consent timestamps, audit logs, retention purging, and data export are implemented to align with Egypt's Personal Data Protection Law (Law No. 151 of 2020), formal legal sign-off is required before production deployment.

---

## 9. Definition of Done Status (`integration`)

- [x] Code and dependencies documented and version-pinned on Python 3.12 across backend and both ML services.
- [x] Public (`/api/v1/*`) and internal (`X-Internal-API-Key`) schemas agreed, versioned, and separated.
- [x] Canonical synthetic datasets (`datasets/` v1.0.0) packaged once with SHA-256 hashes recorded in model metadata.
- [x] Both learned model artifacts (`matching-ranker-v1.0.0` XGBoost and `fee_model_v1.joblib` LightGBM CQR) load cleanly and pass smoke & pytest verification inside their Docker images.
- [x] Full 7-container Docker Compose stack starts healthy and serves bilingual RTL/LTR React UI, FastAPI backend, matching, fee, Postgres, Redis, and private MinIO.
- [x] Unit, integration, security access-matrix, booking bug-fix, and all 8 live ML/fallback/failure paths verified.
- [x] Evaluation results, fallback boundaries, and synthetic-data limitations honestly documented; zero secrets or real patient/identity data committed.

---

<p align="center">
  <strong>Kinly</strong> — Trusted Home Care, Continuous Care Records<br/>
  Elsewedy University of Technology · ML Graduation Project · December 2026
</p>
