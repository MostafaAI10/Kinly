# Kinly Integrated Architecture Overview

For the complete product scope, backend implementation report, database schema, security matrix, API catalog, Docker orchestration, and live verification results, see the unified root [README.md](../README.md).

## Four-Layer Architecture

1. **Presentation Layer (`frontend/` — React 18, TypeScript, Tailwind CSS, Arabic RTL / English LTR):** Served via Nginx on port `3000`, proxying `/api/` strictly to the FastAPI backend (`backend:8000`). Supports Family, Caregiver, and Platform Administrator workflows.
2. **Trusted API Gateway & Core Platform (`backend/` — FastAPI, Gunicorn + Uvicorn, Python 3.12):** Enforces Argon2id + JWT + rotating refresh token replay detection, Redis Lua rate limiting, Section 4.5 RBAC/case-based/time-limited care-file authorization, atomic booking & caregiver overlap locking, private S3 verification document handling, and immutable audit logging.
3. **Learned ML Microservices (`ai-services/` — Internal Network `kinly_net` Only, `X-Internal-API-Key` Protected):**
   - `ai-services/caregiver-matching` (port `8001`): XGBoost `rank:ndcg` (`matching-ranker-v1.0.0`) with exact TreeSHAP explanations and full `eligible_count` reporting.
   - `ai-services/fee-recommendation` (port `8003`): LightGBM quantile regression + Conformalized Quantile Regression (`1.0.0`) with SHAP drivers, `flexible` shift support, and assumption notes.
   - Handoff Summary runs inside `backend/` on the 5-stage PII-redacted grounded extractive pipeline (ready for future `HANDOFF_SERVICE_URL` or server-side `LLM_API_KEY`).
4. **Persistence & Storage Layer (`docker-compose.yml`):** PostgreSQL 16 (22 normalized tables + 2 Alembic migrations), Redis 7, Chainguard distroless MinIO private bucket, and canonical `datasets/` v1.0.0 packaged once at repo root.
