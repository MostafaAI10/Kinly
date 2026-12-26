# =============================================================================
# Kinly Backend — Production Multi-Stage Dockerfile (Python 3.12, Non-Root)
# Build context: repository root (`.`) so `backend/` and `database/` stay aligned.
# Zero-apt-get pure wheel build: fast, deterministic, minimal attack surface.
# =============================================================================

FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build

COPY backend/pyproject.toml /build/backend/pyproject.toml
COPY backend/app /build/backend/app

RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --upgrade pip \
    && /opt/venv/bin/pip install "/build/backend"

# -----------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONPATH="/app/backend"

WORKDIR /app

RUN addgroup --system --gid 1001 kinly \
    && adduser --system --uid 1001 --ingroup kinly --home /home/kinly kinly

COPY --from=builder /opt/venv /opt/venv
COPY alembic.ini /app/alembic.ini
COPY backend /app/backend
COPY database /app/database
COPY datasets /app/datasets
COPY docker/backend/entrypoint.sh /entrypoint.sh

# Normalize line endings (Windows checkout safety) & set non-root ownership
RUN sed -i 's/\r$//' /entrypoint.sh \
    && chmod +x /entrypoint.sh \
    && chown -R kinly:kinly /app /entrypoint.sh

USER kinly

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1

ENTRYPOINT ["/entrypoint.sh"]
