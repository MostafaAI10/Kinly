# Kinly — Backend Architecture, Database, Docker Orchestration & Performance Report

> **Trusted Home Care, Continuous Care Records** — Bilingual (Arabic RTL / English) Home-Care Marketplace, Privacy-by-Design Care Record System, and AI/ML Integration Gateway.
>
> **Document Role:** This `README.md` serves simultaneously as the canonical project README and the comprehensive technical backend & performance report structured for rapid onboarding by both human engineers and AI coding agents.

---

## Quick Context for AI Agents & Engineers

| Property | Value |
|---|---|
| **Project** | Kinly — ML Graduation Project (Elsewedy University of Technology, December 2026) |
| **Branch** | `feature/app` (backend, database, Docker orchestration, tests & benchmarks) |
| **Runtime Stack** | Python `3.12`, FastAPI `0.115.14`, Gunicorn `23.0.0` + Uvicorn `0.34.3`, SQLAlchemy `2.0` (asyncpg), Pydantic `2.10.6`, Alembic `1.14.1` |
| **Data & Infra** | PostgreSQL `16-alpine` (22 tables), Redis `7-alpine` (rate limiting & JTI denylist), Private S3 (`cgr.dev/chainguard/minio:latest`) |
| **API Surface** | **60 OpenAPI endpoints** (`/api/v1/*`) + unprefixed compatibility aliases matching Section 10 of `Kinly-Report.pdf` |
| **Verification** | **22/22 tests passed**, **87% statement coverage** (3,365 statements), **0 `ruff` lint errors**, **0.00% benchmark error rate** across 570 concurrent requests |
| **Live Stack Footprint** | **470.6 MiB** combined RAM across all 4 containers (`kinly-backend` image size: **392 MB**) |
| **Interactive Docs** | Swagger UI: `http://localhost:8000/docs` · ReDoc: `http://localhost:8000/redoc` · OpenAPI JSON: `http://localhost:8000/openapi.json` |
| **Data Policy** | **100% synthetic MVP data.** Decision support only — never medical diagnosis, treatment advice, or emergency response. |

### One-Command Quickstart

```bash
# 1. Configure environment (copy template; never commit .env)
cp .env.example .env

# 2. Build and start the full 4-container stack (runs Alembic migrations & private bucket init automatically)
docker compose up -d --build

# 3. Verify all dependencies are healthy
curl http://localhost:8000/health
curl http://localhost:8000/ready

# 4. Seed synthetic demo accounts + synthetic data from the team's `Datasets` branch
docker compose exec backend python /app/database/seeds/seed_demo.py
# Or from host with git access to `origin/Datasets`:
python database/seeds/seed_from_datasets.py --git-ref origin/Datasets --limit-caregivers 60 --limit-care-files 30 --limit-requests 30
```

---

## 1. Executive Summary & Team Responsibilities

Kinly connects Egyptian families needing professional home care for an elderly relative with **admin-verified nurses and caregivers**, built around a **family-owned, permission-controlled shared care record**. Caregivers access and update a patient's care file strictly within an authorised, time-limited case window; every visit enriches a chronological timeline so incoming caregivers at shift changes never start from zero.

### 1.1 Team Ownership Matrix

| Team Member | Student ID | Role & Workstream | Integration Touchpoint in This Backend |
|---|---:|---|---|
| **Mostafa Abdelhamed** | `240101077` | **Team Lead — Caregiver Matching & Ranking** | `POST /api/v1/match`, `POST /api/v1/match/feedback`, `MATCHING_SERVICE_URL` (`backend/app/services/ml_matching_service.py`) |
| **Nayra Ahmed** | `240103182` | **Care-History Handoff Summary (LLM/NLP)** | `POST /api/v1/handoff/{care_file_id}`, `HANDOFF_SERVICE_URL` / `LLM_API_*` (`backend/app/services/ml_handoff_service.py`, `pii_redactor.py`) |
| **Omar Nasr** | `240102682` | **Fee Recommendation (Quantile Regression)** | `POST /api/v1/price`, `FEE_SERVICE_URL` (`backend/app/services/ml_fee_service.py`) |
| **Momen Ayman** | `240100371` | **Platform Development — Backend, Database, Docker & Integration** | Full FastAPI platform, PostgreSQL schema/migrations, Redis/MinIO security, Docker Compose, tests & benchmarks |
| **Steven Wael** | `240102586` | **Platform Development — Frontend, Backend Integration & Docker** | Frontend client consuming `/api/v1/*` OpenAPI contracts and bilingual Arabic RTL / English payloads |

### 1.2 Report Requirements Coverage Checklist

Every core and architectural requirement specified in `Kinly-Report.pdf` (Sections 3–15) is implemented and verified:

- [x] **Authentication & RBAC (Sec. 4, 5.1, 8.1):** Argon2id password hashing, JWT access tokens, rotating opaque refresh tokens with family-wide replay attack detection, Redis JTI logout revocation, contact verification, and admin account suspension.
- [x] **Strict Section 4.5 Access Matrix:** Role-based, case-based, and time-limited authorization enforced server-side on every care file, medication, visit log, history timeline, handoff summary, and verification document — with Platform Admins explicitly denied default access to patient health records (`403 Forbidden`).
- [x] **Caregiver Onboarding & Private Identity Verification (Sec. 4.2, 9.1, 11.2):** Magic-byte validated image uploads (JPEG/PNG/WEBP only) stored in a strictly private S3/MinIO bucket, never shown to families, reviewed by admins via short-lived (300s) SigV4 presigned URLs, with configurable automatic image purge upon final `approve`/`reject` decision. Zero readable National ID numbers stored in the database.
- [x] **Care Files, Medications & Explicit Consent (Sec. 4.1, 4.3, 9.2, 11.1):** Mandatory `consent_flag=true` recorded with timestamp and PDPL consent version, full medication schedule CRUD, and explicit family access grant/revoke controls.
- [x] **Marketplace Workflow & Double-Booking Prevention (Sec. 9.2, 9.3):** Care requests, verified-only caregiver search & directory filtering, caregiver invitations, offers with live fee guidance signal (`below`/`within`/`above`), and atomic `SELECT ... FOR UPDATE` offer acceptance creating the booking, time-limited care-file access grant, and chat conversation simultaneously.
- [x] **Visit Logging, Timeline, Shift Change & Auto-Expiry (Sec. 9.4, 9.5):** Authorised caregiver visit logging (tasks, medications given, validated vitals JSON, bilingual notes), non-diagnostic stretch red-flag awareness tagging (Sec. 5.3), unified chronological care-history timeline, shift-change handoff support, and automatic caregiver access expiry upon booking completion or cancellation.
- [x] **Messaging, Bilingual Notifications, Ratings & Admin Console (Sec. 4.4, 5.1, 9.6):** Scoped family-caregiver conversations with read receipts, bilingual Arabic/English notifications across all lifecycle events, post-completion 1–5 ratings updating caregiver averages atomically, moderation/dispute reports, immutable audit logs, aggregate platform KPIs (zero raw PHI), and ML latency/validation-failure monitoring.
- [x] **AI/ML Integration Gateways + Cold-Start Baselines (Sec. 6, 8.2, 8.3, 11.3, 15):** Plug-and-play HTTP gateways for Mostafa's Matching service, Nayra's Handoff service / external LLM API, and Omar's Fee service — backed by `Datasets`-aligned deterministic baselines, Arabic/English PII redaction before external LLM transmission, strict source-ID hallucination rejection, `"not recorded"` / `"غير مسجل"` enforcement, and mandatory responsible-AI disclaimers.

---

## 2. System Architecture & Request Flow

Every browser/client request flows strictly through the FastAPI API server, which acts as the sole trusted boundary to PostgreSQL, Redis, private S3 verification storage, external ML microservices, and external LLM APIs. The browser never holds database credentials, S3 admin credentials, model artifacts, or LLM API keys.

```mermaid
flowchart TB
    subgraph Clients["Presentation Layer (Web / Mobile-First React RTL & EN)"]
        FAM["Family Member"]
        CG["Caregiver / Nurse"]
        ADM["Platform Admin"]
    end

    subgraph Gateway["Kinly API Server (FastAPI + Gunicorn/Uvicorn — Non-Root Python 3.12)"]
        MW["Middleware Layer<br/>Request-ID · Security Headers · CORS · Redis Lua Rate Limiter"]
        AUTH["Auth & Access Engine<br/>Argon2id · JWT · Refresh Rotation · RBAC & Time-Limited Case Grants"]
        CORE["Core Marketplace & Care Record APIs<br/>Profiles · Verification · Care Files · Requests · Offers · Bookings · Visits · Chat"]
        MLGW["AI/ML & LLM Integration Gateway<br/>Matching Gateway · Fee Gateway · 5-Stage Handoff Pipeline (PII Redactor + Source-ID Validator)"]
    end

    subgraph DataInfra["Persistence & Security Infrastructure (Docker Compose Network: kinly_net)"]
        PG[("PostgreSQL 16<br/>22 Relational Tables<br/>GIN & Composite Indexes<br/>Immutable Audit Log")]
        RD[("Redis 7<br/>Atomic Rate-Limit Counters<br/>Revoked JWT JTI Denylist")]
        S3[("Private S3 / Chainguard MinIO<br/>Verification ID Images Only<br/>300s Admin Presigned URLs<br/>Auto-Purge on Final Decision")]
    end

    subgraph ExternalAI["Pluggable AI/ML Services (Optional Env Overrides; Built-in Baselines Active by Default)"]
        M_SVC["Matching Service<br/>(Mostafa — POST /match)"]
        H_SVC["Handoff Service / External LLM<br/>(Nayra — POST /handoff)"]
        F_SVC["Fee Service<br/>(Omar — POST /price)"]
    end

    FAM & CG & ADM -->|HTTPS / REST JSON| MW
    MW --> AUTH
    AUTH --> CORE & MLGW
    CORE --> PG & RD & S3
    MLGW --> PG
    MLGW -.->|X-Internal-API-Key| M_SVC & F_SVC
    MLGW -.->|PII-Redacted JSON Only| H_SVC
```

### 2.1 Controlled AI/ML Request Pipelines (Section 8.2)

1. **Caregiver Matching (`POST /api/v1/match`):** Verify family ownership -> **Stage 1 Hard Filters** (`verified` status, `distance_km <= max_distance_km`, `availability_overlap > 0`, `shift_match`) -> **Stage 2 Rank** (external LightGBM/XGBoost service or transparent weighted baseline) -> **Explain** (bilingual EN/AR top reasons) -> Record `MatchFeedback(action="shown")` & `MLInvocationLog`.
2. **Fee Recommendation (`POST /api/v1/price`):** Resolve request/care-file features (hours, shift type, complexity score, medication count, specialized skills, area tier, experience, certifications, urgency) -> Predict `low`/`median`/`high` in `EGP` (external quantile regressor or calibrated area-tier baseline) -> Compare budget or offer rate -> Emit `below`/`within`/`above` signal + top additive pricing drivers + non-binding disclaimer -> Record `MLInvocationLog`.
3. **Care-History Handoff (`POST /api/v1/handoff/{care_file_id}`):** Verify family owner OR actively authorised caregiver (Admin -> `403`) -> **1. Retrieve** care file, medications & recent `window` notes -> **2. Protect** via `pii_redactor.py` (strips Arabic/English names, Egyptian phones, 14-digit National IDs, emails, street/apartment addresses) -> **3. Generate** (external service -> external LLM API with `store: false` -> grounded extractive fallback) -> **4. Validate** schema + verify EVERY `source_note_id` exists in retrieved notes (drop unknown IDs, fill missing sections with `"not recorded"` / `"غير مسجل"`, compute `valid_source_reference_rate`) -> **5. Render & Persist** with mandatory non-medical-advice disclaimer -> Audit & telemetry logs.

---

## 3. Repository Structure & File Index

AI agents navigating this repository can jump directly to any responsibility using this map:

```text
Kinly/
├── README.md                                  # This comprehensive backend report & project README
├── LICENSE                                    # Repository license
├── .env.example                               # Complete documented environment configuration template
├── .gitignore / .dockerignore                 # Git hygiene & minimal 29 KB Docker build context
├── alembic.ini                                # Root Alembic migration config (points to database/migrations)
├── docker-compose.yml                         # 4-service Docker orchestration + permissions init container
├── docker/
│   ├── postgres/init.sql                      # Enables pgcrypto & pg_trgm extensions
│   └── backend/entrypoint.sh                  # Runs Alembic upgrade, verifies private S3 bucket, starts Gunicorn
├── database/
│   ├── migrations/
│   │   ├── env.py                             # Async SQLAlchemy Alembic environment
│   │   └── versions/331bec084e5a_initial_kinly_schema.py  # Full 22-table initial migration
│   └── seeds/
│       ├── seed_demo.py                       # Idempotent synthetic demo accounts & records
│       └── seed_from_datasets.py              # Loads synthetic CSVs directly from `origin/Datasets` branch
├── docs/
│   ├── architecture.md                        # Concise architectural summary
│   ├── integration-guide.md                   # Frontend & AI/ML teammate integration guide
│   └── api-contracts/                         # Machine-readable JSON contracts (matching, handoff, fee)
└── backend/
    ├── Dockerfile                             # Multi-stage non-root Python 3.12 slim image (zero apt-get)
    ├── pyproject.toml                         # Dependencies, Ruff rules, Pytest & greenlet coverage config
    ├── app/
    │   ├── main.py                            # FastAPI factory, lifespan, middleware, /metrics, router mounts
    │   ├── core/
    │   │   ├── config.py                      # Pydantic Settings (env-driven configuration)
    │   │   ├── security.py                    # Argon2id hashing, JWT HS256 encode/decode, opaque SHA-256
    │   │   ├── rate_limit.py                  # Async Redis client, atomic Lua rate limiter, JTI denylist
    │   │   ├── storage.py                     # Magic-byte image validation & private S3/MinIO service
    │   │   ├── vocabularies.py                # 1:1 `Datasets` branch Egypt areas, skills, conditions, distances
    │   │   ├── i18n.py                        # Bilingual Arabic/English disclaimers & language resolution
    │   │   ├── exceptions.py                  # Structured `AppError` & bilingual JSON error handlers
    │   │   └── logging.py                     # Structured JSON logging via structlog
    │   ├── db/
    │   │   ├── base.py                        # SQLAlchemy 2.0 DeclarativeBase, naming conventions, mixins
    │   │   ├── session.py                     # Async engine/pool (`NullPool` in tests, pool=20 in runtime)
    │   │   └── models/                        # Modular ORM models (user, caregiver, care_file, marketplace, care_history, communication, governance)
    │   ├── schemas/                           # Pydantic v2 DTOs (auth, caregiver, care_file, marketplace, care_history, communication, ml, common)
    │   ├── services/
    │   │   ├── access_service.py              # Enforces Section 4.5 Access Matrix & time-limited grants
    │   │   ├── audit_service.py               # Immutable non-PHI audit trail writer
    │   │   ├── notification_service.py        # Bilingual notification helper
    │   │   ├── pii_redactor.py                # Arabic/English PII & Arabic-Indic digit redaction engine
    │   │   ├── red_flag_service.py            # Non-diagnostic bilingual visit note awareness flags
    │   │   ├── ml_matching_service.py         # Matching gateway + 2-stage hard-filter & weighted ranker
    │   │   ├── ml_handoff_service.py          # 5-stage handoff pipeline + strict source-ID hallucination gate
    │   │   └── ml_fee_service.py              # Fee gateway + calibrated area-tier & complexity estimator
    │   └── api/
    │       ├── deps.py                        # JWT auth, role guards, verified caregiver guard, rate limiters
    │       ├── router.py                      # Aggregates all v1 routers
    │       └── v1/                            # health, auth, caregivers, care_files, requests_offers, bookings_visits, messaging_notifications, admin, ml, privacy
    ├── tests/
    │   ├── conftest.py                        # Live PostgreSQL (`kinly_test`) + Redis + MinIO async fixtures
    │   ├── unit/                              # 13 unit tests (security, PII redactor, handoff validator, storage, red flags, vocabularies)
    │   └── integration/                       # 9 deep integration/security/E2E tests (auth replay, Section 4.5 matrix, MinIO presigned/purge, race concurrency, full workflow)
    └── benchmarks/
        └── run_benchmark.py                   # Async concurrent load & latency benchmark harness
```

---

## 4. Database Architecture & Schema Dictionary (PostgreSQL 16)

All 22 relational tables use **UUID primary keys**, UTC **`TIMESTAMPTZ`**, strict database-level **`CHECK` constraints**, referential integrity foreign keys, and optional indexed `external_ref` columns (`CG0001`, `HCF0001`, `MR00001`, `VN00001`, `MED00001`, `AP001`) so records from the `Datasets` Git branch map 1:1 without weakening UUID security.

### 4.1 Entity-Relationship Diagram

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

### 4.2 Complete Table Dictionary (22 Application Tables)

| # | Table | Purpose & Key Constraints | Key Indexes | `Datasets` Alignment |
|---|---|---|---|---|
| 1 | `users` | Accounts (`family`, `caregiver`, `admin`), Argon2id `password_hash`, `language` (`ar`/`en`), verification & suspension state | `email` (unique), `phone` (unique), `(role, is_active)` | `external_ref` |
| 2 | `refresh_tokens` | SHA-256 hashed rotating refresh tokens grouped by `token_family_id` for replay detection | `token_hash` (unique), `token_family_id`, `(user_id, revoked_at)` | — |
| 3 | `caregiver_profiles` | Area/governorate/tier, experience, `ARRAY(TEXT)` skills/certs/days/shifts/languages, `hourly_fee_egp`, `verification_status`, rating stats | `(verification_status, area, hourly_fee_egp)`, `(governorate, verification_status)`, **GIN** on `specialties`, `available_days`, `languages` | `matching/caregivers.csv` |
| 4 | `verification_documents` | Private S3 `storage_key`, MIME/size/SHA-256, `document_type` (`syndicate_id`/`national_id`), reviewer metadata & `purged_at` retention timestamp. **Zero readable National IDs.** | `(caregiver_id, document_type)`, `(status, created_at)` | — |
| 5 | `care_files` | Patient pseudonym, age band, conditions, mobility, complexity, language, area, notes, mandatory `CHECK (consent_flag = true)` + `consent_recorded_at` | `(family_id, is_archived)`, `area` | `handoff/care_files.csv` |
| 6 | `medications` | Medication name, dose, schedule, `status` (`active`/`changed`/`discontinued`), `effective_date`, optional FK to `visit_notes.id` | `(care_file_id, status)` | `handoff/medication_records.csv` |
| 7 | `care_file_access_grants` | Explicit time-limited case-based grants (`starts_at`, `expires_at`, `revoked_at`, optional `booking_id`) | `(care_file_id, caregiver_id, expires_at)` | — |
| 8 | `care_requests` | Dates, requested days/shift/hours, `required_skills[]`, `max_distance_km`, `budget_egp`, urgency, status (`open`/`matched`/`closed`/`cancelled`) | `(status, area, created_at)`, `(family_id, status)`, **GIN** on `required_skills` | `matching/care_requests.csv` |
| 9 | `care_request_invitations` | Family invitations to verified caregivers; `UNIQUE (request_id, caregiver_id)` | `(caregiver_id, status)` | — |
| 10 | `offers` | Caregiver rate, schedule, message, live `fee_signal` (`below`/`within`/`above`), status; `UNIQUE (request_id, caregiver_id)` | `(request_id, status)`, `(caregiver_id, status)` | — |
| 11 | `bookings` | Confirmed case binding `UNIQUE request_id` & `UNIQUE offer_id`, time window, `agreed_rate_egp`, status (`confirmed`/`in_progress`/`completed`/`cancelled`) | `(family_id, status)`, `(caregiver_id, status)`, `(care_file_id, status)` | — |
| 12 | `visit_notes` | Visit timestamp, `event_type`, `status_tag`, bilingual `free_text`, `tasks_completed[]`, `medications_given` JSONB, `vitals` JSONB, non-diagnostic `red_flags[]` & `urgency_level` | `(care_file_id, visited_at)`, `(booking_id, visited_at)` | `handoff/visit_notes.csv` |
| 13 | `handoff_summaries` | Persisted validated handoff `output_json` JSONB, `source_note_ids[]`, `valid_source_reference_rate`, `pii_redactions_count`, `model_version`, mandatory `disclaimer` | `(care_file_id, created_at)` | `handoff/handoff_evaluations.csv` |
| 14 | `ratings` | Post-completion 1–5 family review; `UNIQUE booking_id` prevents duplicate ratings | `(caregiver_id, created_at)` | — |
| 15 | `match_feedback` | Ranker feedback loop (`shown`, `viewed`, `invited`, `accepted`, `declined`), `shown_rank`, `predicted_score`, `model_version` | `(request_id, caregiver_id)`, `(action, created_at)` | `matching/matching_pairs.csv` |
| 16 | `conversations` | Family–caregiver messaging thread scoped to optional request/booking | `(family_id, last_message_at)`, `(caregiver_id, last_message_at)` | — |
| 17 | `messages` | Conversation messages with `read_at` timestamps | `(conversation_id, created_at)` | — |
| 18 | `notifications` | Bilingual in-app notifications (`title_en`/`title_ar`, `body_en`/`body_ar`, read state) | `(user_id, is_read, created_at)` | — |
| 19 | `audit_logs` | Immutable access & security log (`actor_user_id`, `action`, `resource_type`, `resource_id`, `outcome`, `ip_address`, `request_id`, non-PHI `metadata_json`) | `(resource_type, resource_id, created_at)`, `(actor_user_id, created_at)`, `(action, created_at)` | — |
| 20 | `moderation_reports` | User-submitted safety/dispute reports triaged by Platform Admins | `(status, created_at)` | — |
| 21 | `ml_invocation_logs` | Operational ML telemetry: latency ms, `source_mode`, `validation_failed`, `score_summary_json` | `(feature, created_at)` | — |
| 22 | `area_pricing_baselines` | Quarterly synthetic EGP median rates per Egyptian area & tier | `(area, period)` | `fee_recommendation/area_pricing.csv` |

---

## 5. Security, Privacy & Compliance Architecture

### 5.1 Enforced Section 4.5 Access Matrix

Implemented centrally in `backend/app/services/access_service.py` and `backend/app/api/deps.py`, and verified positively and negatively by `tests/integration/test_access_matrix_security.py`:

| Resource | Family | Caregiver | Platform Admin | Audit Logged? |
|---|---|---|---|---|
| **Care file & medications** | Full CRUD (**own files only**) | **Read-only**, strictly when `verified` AND holding an active, non-revoked, non-expired `CareFileAccessGrant` | **No access by default (`403 Forbidden`)** | Yes (allowed & denied) |
| **Visit notes & care history** | Read (**own care files only**) | **Read & Write**, strictly when assigned to active booking with valid `CareFileAccessGrant` | **No access by default (`403 Forbidden`)** | Yes (allowed & denied) |
| **Caregiver profile** | Read (**admin-verified only**; unverified/rejected return `404`) | Own profile (Read & Update) | Read all | — |
| **Verification documents** | **None (`403 Forbidden`)**; sees Verified badge only | Upload own images & view own metadata | Review via **300s presigned URLs** + decision | Yes (upload, URL issue, decision, purge) |
| **Care requests** | Own requests (CRUD & invite) | Open or invited requests (**verified caregivers only**; unverified -> `403`) | Moderation access | Yes |
| **Handoff summary** | Generate & Read (**own care files**) | Generate & Read (**authorised cases only**) | **None (`403 Forbidden`)** | Yes (allowed & denied) |

### 5.2 Defense-in-Depth Controls

- **Password Storage:** OWASP-recommended **Argon2id** (`time_cost=2`, `memory_cost=65536 KiB`, `parallelism=2`, `hash_len=32`) with transparent rehash check on login.
- **Session & Token Hardening:** Short-lived JWT access tokens (15 min) carrying unique `jti`; logout blacklists the `jti` immediately in Redis until natural expiry. Refresh tokens (7 days) are opaque 48-byte tokens stored only as SHA-256 digests and rotated on every refresh. **Replaying any previously rotated refresh token triggers automatic revocation of the entire `token_family_id`.**
- **Concurrency Safety:** `POST /api/v1/offers/{offer_id}/accept` acquires a PostgreSQL row-level `SELECT ... FOR UPDATE` lock on the parent `care_requests` row, guaranteeing atomic booking creation and preventing double-booking race conditions (`200` + `409` verified under concurrent `asyncio.gather`).
- **Private Verification Storage & Retention (Section 11.2):** Uploads undergo strict magic-byte signature validation (JPEG `FFD8FF`, PNG `89504E47`, WEBP `RIFF...WEBP`; SVG/HTML/executables rejected with `415`, files >5 MB rejected with `413`). Objects reside in a strictly private S3/MinIO bucket (anonymous GET verified as `403`). Admins view images via short-lived 300-second SigV4 presigned URLs. When `RETENTION_DELETE_VERIFICATION_DOCS_ON_FINAL_DECISION=true`, raw image blobs are automatically deleted from S3 upon final `approve` or `reject` decision (`purged_at` recorded; subsequent signed-URL requests return `410 Gone`).
- **PII Redaction & Zero-Hallucination Handoff Gate (Section 6.2 & 11.3):** Before calling any external handoff service or LLM API, `pii_redactor.py` normalizes Arabic-Indic digits (`٠١٢٣٤٥٦٧٨٩`) and redacts known patient/family/caregiver names, Arabic/English honorifics, Egyptian mobile/landline phone numbers (`+201x`, `01[0125]...`), 14-digit Egyptian National IDs, emails, and exact street/building/apartment addresses. Returned handoff JSON is validated strictly against the retrieved `allowed_note_ids` set; any statement citing an unknown/fabricated `note_id` is stripped and flagged in `ml_invocation_logs`.
- **Rate Limiting & HTTP Hardening:** Atomic Redis Lua fixed-window rate limiter (`120 req/min` default, `15 req/min` auth, `30 req/min` AI, with `X-RateLimit-*` & `Retry-After` headers and graceful fallback), strict CORS allowlist, and OWASP headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `X-Request-ID`).
- **PDPL Compliance Support (Egypt Law No. 151 of 2020):** Explicit recorded family consent (`consent_flag`, `consent_recorded_at`, `consent_version`), bilingual privacy/retention disclosure (`GET /api/v1/privacy/notice`), and authenticated user data export (`GET /api/v1/privacy/my-data`).

---

## 6. Complete REST API Reference

All canonical routes live under **`/api/v1`** (documented in `/docs` and `/openapi.json`). For direct compatibility with the example paths in Section 10 of `Kinly-Report.pdf`, unprefixed aliases (e.g., `/match`, `/price`, `/handoff/{care_file_id}`, `/auth/login`) are also mounted (`include_in_schema=False`).

| Domain | Method & Path (`/api/v1/...`) | Auth / Role | Purpose |
|---|---|---|---|
| **Health** | `GET /health`, `GET /ready`, `GET /metrics` | Public | Liveness, deep dependency readiness (PG+Redis+S3), and runtime counters |
| **Auth** | `POST /auth/register`, `POST /auth/login` | Public (RL: 15/m) | Register (`family`/`caregiver`), login via email or phone |
| **Auth** | `POST /auth/refresh`, `POST /auth/logout` | Public / Bearer | Rotating refresh (replay-safe), JTI-revoking logout |
| **Auth** | `POST /auth/verify-contact`, `GET /auth/me`, `PATCH /auth/me` | Authenticated | 6-digit email/phone verification, view/update profile & language (`ar`/`en`) |
| **Caregivers** | `GET /caregivers/me`, `PUT /caregivers/me` | `caregiver` | View/update professional profile (area auto-maps governorate & tier) |
| **Caregivers** | `POST /caregivers/me/documents`, `GET /caregivers/me/documents` | `caregiver` | Upload private `syndicate_id` / `national_id` image; list own metadata |
| **Caregivers** | `GET /caregivers`, `GET /caregivers/{id}`, `GET /caregivers/{id}/ratings` | Authenticated | Search verified caregivers (area, skill, shift, day, fee, rating); families see **verified only** |
| **Care Files** | `POST /care-files`, `GET /care-files`, `GET /care-files/{id}`, `PUT /care-files/{id}`, `DELETE /care-files/{id}` | `family` / auth `caregiver` | Consent-gated care file CRUD & archive (Admin -> `403`, audited) |
| **Medications** | `POST /care-files/{id}/medications`, `GET ...`, `PUT .../{med_id}`, `DELETE .../{med_id}` | `family` (W) / auth `caregiver` (R) | Medication schedule management (Admin -> `403`) |
| **Access Grants** | `GET /care-files/{id}/access`, `POST /care-files/{id}/access`, `POST /care-files/{id}/access/{grant_id}/revoke` | `family` (owner) | Inspect, grant, or immediately revoke caregiver time-limited access |
| **Requests** | `POST /requests`, `GET /requests`, `GET /requests/{id}`, `PATCH /requests/{id}` | `family` / verified `caregiver` / `admin` | Publish & browse care requests (unverified caregivers -> `403`) |
| **Invitations** | `POST /requests/{id}/invitations`, `GET /invitations` | `family` / verified `caregiver` | Invite verified caregiver (also logs `MatchFeedback(action="invited")`) |
| **Offers** | `POST /requests/{id}/offers`, `GET /requests/{id}/offers`, `POST /offers/{id}/accept`, `POST /offers/{id}/decline`, `POST /offers/{id}/withdraw` | verified `caregiver` / `family` | Submit offer (auto-tagged with `fee_signal`), atomic lock-safe acceptance into Booking + AccessGrant + Conversation |
| **Bookings** | `GET /bookings`, `GET /bookings/{id}`, `POST /bookings/{id}/start`, `POST /bookings/{id}/complete`, `POST /bookings/{id}/cancel` | Participant | Lifecycle transitions; `complete` & `cancel` **automatically expire/revoke caregiver access** |
| **Visits & History** | `POST /bookings/{id}/visits`, `GET /care-files/{id}/history` | Authorised `caregiver` / `family` | Visit logging (tasks, meds, vitals, non-diagnostic red flags) & unified chronological timeline (Admin -> `403`) |
| **Ratings** | `POST /bookings/{id}/rating` | `family` (owner) | 1–5 review after completion (once per booking); updates caregiver averages |
| **Messaging** | `POST /conversations`, `GET /conversations`, `GET /conversations/{id}/messages`, `POST /conversations/{id}/messages`, `POST /conversations/{id}/read` | Participant | Family–verified caregiver messaging & read receipts |
| **Notifications** | `GET /notifications`, `PATCH /notifications/{id}/read`, `POST /notifications/read-all` | Authenticated | Bilingual in-app notifications |
| **Reports** | `POST /reports` | Authenticated | File safety or dispute report for admin moderation |
| **Admin Console** | `GET /admin/verifications`, `GET /admin/verifications/documents/{id}/signed-url`, `POST /admin/verifications/{caregiver_id}/decision` | `admin` | Verification queue, 300s private presigned URL, approve/reject/resubmit + retention purge |
| **Admin Console** | `GET /admin/reports`, `PATCH /admin/reports/{id}`, `POST /admin/users/{id}/suspend`, `POST /admin/users/{id}/unsuspend` | `admin` | Dispute moderation & immediate account suspension (revokes sessions) |
| **Admin Console** | `GET /admin/stats`, `GET /admin/ml-monitoring`, `GET /admin/audit-logs` | `admin` | Aggregate KPIs (zero PHI), ML latency/failure percentiles, immutable audit trail |
| **AI/ML Gateway** | `POST /match`, `POST /match/feedback`, `POST /price`, `POST /handoff/{care_file_id}`, `GET /care-files/{care_file_id}/handoffs` | Role-guarded (RL: 30/m) | Caregiver ranking, feedback loop, EGP fee guidance, PII-redacted validated handoffs |
| **Privacy** | `GET /privacy/notice`, `GET /privacy/my-data` | Public / Authenticated | Egypt Law No. 151/2020 privacy notice & data-subject export |

> Machine-readable AI integration contract examples live in [docs/api-contracts/matching.json](docs/api-contracts/matching.json), [docs/api-contracts/handoff.json](docs/api-contracts/handoff.json), [docs/api-contracts/fee.json](docs/api-contracts/fee.json), and [docs/integration-guide.md](docs/integration-guide.md).

---

## 7. Docker Orchestration & Environment Configuration

`docker-compose.yml` orchestrates the entire backend stack on an isolated bridge network (`kinly_net`) with named persistent volumes and dependency-ordered healthchecks:

| Service | Container | Image | Exposed Ports | Key Configuration & Security Hardening |
|---|---|---|---|---|
| `postgres` | `kinly-postgres` | `postgres:16-alpine` | `5432` | Extensions (`pgcrypto`, `pg_trgm`), `pg_isready` healthcheck, persistent `kinly_pgdata` volume |
| `redis` | `kinly-redis` | `redis:7-alpine` | `6379` | Password-authenticated (`--requirepass`), AOF persistence, `maxmemory 256mb`, `allkeys-lru` |
| `minio-perms` | `kinly-minio-perms` | `alpine:3.20` | — | One-shot init container setting non-root `65532:65532` ownership on `/data` volume |
| `minio` | `kinly-minio` | `cgr.dev/chainguard/minio:latest` | `9000` (S3), `9001` (UI) | Hardened zero-CVE distroless non-root S3 server (chosen because official `minio/minio` Docker Hub/Quay images were archived); strictly private bucket |
| `backend` | `kinly-backend` | Multi-stage `python:3.12-slim` (**392 MB**) | `8000` | Runs as non-root `kinly` (UID 1001); zero `apt-get` pure-wheel build; runs `alembic upgrade head` & verifies private S3 bucket on startup; serves 2 Gunicorn/Uvicorn workers; built-in `/health` check |

### Plugging In Team AI Services via `.env`

Leave `MATCHING_SERVICE_URL`, `HANDOFF_SERVICE_URL`, `FEE_SERVICE_URL`, and `LLM_API_KEY` empty to run 100% standalone with calibrated deterministic baselines. Populate any variable in `.env` to transparently route through the live ML service or external LLM API with automatic schema validation and fallback protection.

---

## 8. Testing, Security Verification & Live Performance Benchmarks

All checks, tests, and load benchmarks below were executed against the **live Dockerized PostgreSQL 16 + Redis 7 + Chainguard MinIO + FastAPI stack** (seeded with both synthetic demo data and `origin/Datasets` CSV records: 69 users, 65 caregivers, 31 care files, 75 medications, 301 visit notes, 31 care requests, 125 area pricing baselines).

### 8.1 Static Analysis, Migrations & Automated Test Results

| Verification Check | Command | Measured Result |
|---|---|---|
| **Static Lint & Security Rules (`ruff`)** | `ruff check app tests benchmarks` | **0 errors** (`E, F, I, UP, B, SIM, S` rulesets) |
| **Alembic Migration Round-Trip** | `alembic upgrade head` -> `downgrade base` -> `upgrade head` | **PASS** (22 application tables + `alembic_version`, all GIN/B-tree indexes & constraints) |
| **Idempotent Seed Verification** | `seed_demo.py` + `seed_from_datasets.py` + repeat `seed_demo.py` | **PASS** (60 caregivers, 30 care files, 299 visit notes, 73 meds, 30 requests, 100 area prices loaded; 0 duplicates on re-run) |
| **Unit Tests** (`tests/unit/`) | `pytest tests/unit` | **13 / 13 PASSED** (Argon2id/JWT, EN/AR PII redactor, handoff hallucination rejection, magic-byte validation, red-flag negation, `Datasets` vocabularies) |
| **Integration, Security & E2E Suite** (`tests/integration/`) | `pytest --cov=app --cov-report=term-missing` | **22 / 22 PASSED in 31.31s** (0 failures, 0 errors; live PG + Redis + MinIO) |
| **Overall Statement Coverage** | `pytest --cov=app` (`concurrency=["greenlet","thread"]`) | **87%** (2,943 / 3,365 statements covered) |

#### Per-Module Coverage Highlights (Security & Core Modules)

| Module | Coverage | What Was Verified |
|---|---:|---|
| `app/db/models/*` & `app/schemas/*` | **97–100%** | Every table, constraint, index, and Pydantic v2 validator |
| `app/core/security.py` | **98%** | Argon2id hashing/verify, JWT issuance/expiration/tamper checks |
| `app/services/pii_redactor.py` | **98%** | Arabic/English names, Egyptian phones, Arabic-Indic digits, 14-digit National IDs, emails, addresses |
| `app/services/audit_service.py` | **94%** | Immutable allowed/denied access logging with IP & `request_id` |
| `app/api/v1/admin.py` | **93%** | Verification approve/reject/resubmit, 300s presigned URLs, retention purge (`410 Gone`), suspension, reports, KPIs, ML monitoring |
| `app/services/access_service.py` | **92%** | Full Section 4.5 Access Matrix (admin blocked, family isolation, active/revoked/expired caregiver grants) |
| `app/api/v1/auth.py` | **91%** | Register, contact verify, email/phone login, refresh rotation, replay-attack family revocation, Redis JTI logout |
| `app/core/storage.py` | **87%** | Magic-byte filtering (rejects SVG/EXE), live private MinIO upload, real SigV4 signed GET (`200`), unsigned GET (`403`), retention delete |
| `app/api/v1/care_files.py` | **87%** | Consent enforcement (`422` if false), CRUD, medications, access grant/revoke, archive cascade |
| `app/services/ml_fee_service.py` / `ml_matching_service.py` / `ml_handoff_service.py` | **84% / 81% / 77%** | Hard filters, scoring, bilingual reasons, EGP range & signals, PII redaction, hallucination rejection, telemetry logging (uncovered branches are external HTTP upstream branches active only when external URLs are set) |

### 8.2 Live Docker Performance Benchmark Results

Executed via `backend/benchmarks/run_benchmark.py` against `http://127.0.0.1:8000` (2 Gunicorn/Uvicorn workers inside `kinly-backend` talking to `kinly-postgres`, `kinly-redis`, and `kinly-minio` over `kinly_net`; rate limiting temporarily bypassed during raw throughput load testing and immediately re-enabled afterward).

| Endpoint Benchmark | Concurrency | Requests | Errors | Throughput (RPS) | Mean (ms) | p50 (ms) | p95 (ms) | p99 (ms) | Max (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `GET /health` (Liveness) | 20 | 100 | **0** | **232.2** | 78.64 | 60.44 | 188.10 | 266.75 | 275.20 |
| `GET /ready` (PG + Redis + MinIO) | 10 | 40 | **0** | **146.9** | 63.82 | 28.29 | 260.90 | 270.71 | 270.71 |
| `POST /api/v1/auth/login` (Argon2id 64 MiB + JWT + DB) | 4 | 20 | **0** | **14.5** | 274.09 | 269.61 | 317.61 | 320.03 | 320.03 |
| `GET /api/v1/caregivers` (Verified + GIN Specialty Filter) | 16 | 80 | **0** | **198.0** | 73.75 | 67.25 | 168.15 | 184.95 | 191.85 |
| `GET /api/v1/care-files/{id}` (RBAC + Immutable Audit Write) | 16 | 80 | **0** | **146.3** | 97.54 | 82.65 | 222.03 | 249.62 | 328.33 |
| `GET /api/v1/care-files/{id}/history` (Unified Timeline) | 12 | 60 | **0** | **163.1** | 65.62 | 62.37 | 106.13 | 127.27 | 131.46 |
| `POST /api/v1/match` (Hard Filters + Ranking + Telemetry) | 10 | 50 | **0** | **104.2** | 89.14 | 72.87 | 203.49 | 212.30 | 212.30 |
| `POST /api/v1/price` (Area Baseline + Quantile Drivers) | 12 | 60 | **0** | **175.9** | 62.43 | 67.33 | 102.35 | 113.57 | 124.51 |
| `POST /api/v1/handoff/{id}` (PII Redact + Validate + Persist) | 8 | 40 | **0** | **161.4** | 45.86 | 47.21 | 75.60 | 88.94 | 88.94 |
| `GET /api/v1/admin/stats` (Aggregate Multi-Table KPIs) | 8 | 40 | **0** | **198.6** | 37.72 | 35.38 | 66.84 | 71.00 | 71.00 |
| **TOTAL / OVERALL** | **Up to 20** | **570** | **0 (0.00%)** | **104–232 RPS** (non-auth) | **42.3 ms** (server avg) | **28–83 ms** | **67–261 ms** | **71–271 ms** | — |

> **Performance Engineering Notes:**
> - **Login latency (~270 ms p50)** is intentionally dominated by OWASP Argon2id (`memory_cost=65536 KiB`, `time_cost=2`) to resist offline/online credential brute-forcing.
> - **PostgreSQL filtered caregiver query execution time** measured via `EXPLAIN ANALYZE` is **0.128 ms** (with GIN indexes on `specialties`, `available_days`, `languages`, and `required_skills` ready for large-scale datasets).
> - **Zero 5xx errors** and **0 failed requests** across all 570 concurrent benchmark calls.

### 8.3 Live Container Resource Footprint (`docker stats --no-stream`)

| Container | Image | CPU % (Post-Load) | Memory Usage | Network I/O |
|---|---|---:|---:|---:|
| `kinly-backend` | `kinly-backend:latest` (392 MB) | 0.30% | **246.1 MiB** | 4.47 MB / 3.07 MB |
| `kinly-postgres` | `postgres:16-alpine` | 0.02% | **153.3 MiB** | 5.44 MB / 7.46 MB |
| `kinly-minio` | `cgr.dev/chainguard/minio:latest` | 0.06% | **63.82 MiB** | 132 kB / 79.7 kB |
| `kinly-redis` | `redis:7-alpine` | 0.34% | **7.38 MiB** | 232 kB / 108 kB |
| **Total Stack** | **4 Containers** | **< 1% idle** | **470.6 MiB** | — |

---

## 9. Synthetic Demo Accounts & Local Testing Commands

Seeded automatically by `database/seeds/seed_demo.py` (all synthetic, non-production accounts; shared password: `KinlyDemo2026!`):

| Role | Email | Phone | Verification Status | Purpose |
|---|---|---|---|---|
| **Admin** | `admin@kinly.demo` | `+201000000001` | — | Verification review, moderation, stats, ML monitoring |
| **Family 1** | `family1@kinly.demo` | `+201000000101` | Verified | Owns `DEMO-CF0001`, 2 medications, 2 Arabic visit notes, `DEMO-REQ01` |
| **Family 2** | `family2@kinly.demo` | `+201000000102` | Verified | Cross-family isolation testing |
| **Caregiver (Verified)** | `caregiver.verified1@kinly.demo` | `+201000000201` | `verified` | Nasr City, 9 yrs exp, 4.85 rating |
| **Caregiver (Verified)** | `caregiver.verified2@kinly.demo` | `+201000000202` | `verified` | Heliopolis, 12 yrs exp, night/overnight |
| **Caregiver (Verified)** | `caregiver.verified3@kinly.demo` | `+201000000203` | `verified` | Maadi, 5 yrs exp, bilingual |
| **Caregiver (Pending)** | `caregiver.pending@kinly.demo` | `+201000000204` | `pending` | Hidden from family search; tests admin approval queue |
| **Caregiver (Rejected)** | `caregiver.rejected@kinly.demo` | `+201000000205` | `rejected` | Hidden from family search |

### Running Tests & Benchmarks Locally

```bash
cd backend
# Lint check
ruff check app tests benchmarks

# Full unit + integration + security access-matrix + E2E suite (requires Postgres, Redis, MinIO up + `kinly_test` DB)
pytest --cov=app --cov-report=term-missing

# Live concurrent performance benchmark against Dockerized stack
python benchmarks/run_benchmark.py
```

---

## 10. Honest Limitations & MVP Boundaries (Section 5.4 & 6.4)

- **Synthetic Data Only:** All seeded accounts, care records, visit notes, pricing baselines, and built-in ML fallback models are derived from synthetic MVP data (`Datasets` branch v1.0.0) and do not represent real clinical records or validated Egyptian market performance.
- **No Real Payment Processing:** Rates are agreed within Kinly and settled externally; payment gateway integration is post-MVP work.
- **Manual Admin Verification:** Verification relies on human administrator inspection of uploaded Syndicate ID and National ID images via private short-lived URLs; Kinly does not claim automated validation against official Egyptian government or syndicate registries.
- **Decision Support, Not Medical Advice:** Handoff summaries and visit red-flag highlights are organizational aids grounded in logged notes; they can miss nuances and never replace medical judgment, emergency services, or direct caregiver handover.
- **Legal Review:** While consent recording, retention purging, audit logging, and data export are built in to align with Egypt's Personal Data Protection Law (Law No. 151 of 2020), formal legal sign-off is required prior to any real-world deployment.

---

<p align="center">
  <strong>Kinly</strong> — Trusted Home Care, Continuous Care Records<br/>
  Elsewedy University of Technology · ML Graduation Project · December 2026
</p>
