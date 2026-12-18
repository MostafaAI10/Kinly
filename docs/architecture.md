# Kinly Backend Architecture Overview

For the complete, authoritative backend architecture, database schema, security access matrix, API catalog, Docker orchestration, and live performance benchmark report, see the root [README.md](../README.md).

## Architectural Layers

1. **Presentation Layer (React / Tailwind, Arabic RTL & English)**: Communicates strictly over HTTPS/REST with the FastAPI gateway. Never touches PostgreSQL, private S3 storage, model artifacts, or external LLM credentials directly.
2. **Application & Integration Gateway (`backend/app/`)**: Async FastAPI server running under Gunicorn + Uvicorn workers inside a non-root Python 3.12 container. Enforces Argon2id/JWT authentication, rotating refresh tokens with replay detection, Redis rate limiting, Section 4.5 RBAC/case-based/time-limited authorization, immutable audit logging, and bilingual localization.
3. **Persistence & Infrastructure Layer (`docker-compose.yml`)**:
   - **PostgreSQL 16** (22 normalized relational tables, GIN array indexes, JSONB telemetry/vitals, transactional row-locking via `SELECT ... FOR UPDATE`).
   - **Redis 7** (atomic Lua sliding/fixed-window rate limiting + access-token JTI revocation denylist).
   - **Private S3 Storage (Chainguard MinIO)** (strictly private bucket `kinly-verification-docs` for Egyptian Nursing Syndicate ID & National ID images, accessed solely by admins via 300s SigV4 presigned URLs and auto-purged upon final verification decision).
4. **AI/ML & LLM Gateway Layer (`backend/app/services/ml_*.py`)**:
   - Pluggable HTTP gateway to Mostafa's Matching service, Nayra's Handoff service (or server-side LLM API), and Omar's Fee Recommendation service.
   - Server-side bilingual Arabic/English PII redaction (`pii_redactor.py`), strict source-ID validation against hallucination (`validate_and_ground_handoff_payload`), deterministic cold-start baselines, and `ml_invocation_logs` telemetry.
