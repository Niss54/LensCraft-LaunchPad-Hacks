# Single image: the Vue app is built and served by the FastAPI service, so the
# deployment is one Cloud Run or Railway service on one origin. No CORS, no
# second URL, and the session cookie works without cross-site configuration.

# --- build the frontend ---------------------------------------------------
FROM node:22-slim AS frontend

WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
ARG VITE_FIREBASE_API_KEY=""
ARG VITE_FIREBASE_AUTH_DOMAIN=""
ARG VITE_FIREBASE_PROJECT_ID=""
ARG VITE_FIREBASE_STORAGE_BUCKET=""
ARG VITE_FIREBASE_MESSAGING_SENDER_ID=""
ARG VITE_FIREBASE_APP_ID=""
ARG VITE_RECAPTCHA_ENTERPRISE_SITE_KEY=""
ARG VITE_APPCHECK_DEBUG_TOKEN=""
ENV VITE_FIREBASE_API_KEY=$VITE_FIREBASE_API_KEY \
    VITE_FIREBASE_AUTH_DOMAIN=$VITE_FIREBASE_AUTH_DOMAIN \
    VITE_FIREBASE_PROJECT_ID=$VITE_FIREBASE_PROJECT_ID \
    VITE_FIREBASE_STORAGE_BUCKET=$VITE_FIREBASE_STORAGE_BUCKET \
    VITE_FIREBASE_MESSAGING_SENDER_ID=$VITE_FIREBASE_MESSAGING_SENDER_ID \
    VITE_FIREBASE_APP_ID=$VITE_FIREBASE_APP_ID \
    VITE_RECAPTCHA_ENTERPRISE_SITE_KEY=$VITE_RECAPTCHA_ENTERPRISE_SITE_KEY \
    VITE_APPCHECK_DEBUG_TOKEN=$VITE_APPCHECK_DEBUG_TOKEN
RUN npm run build

# --- runtime --------------------------------------------------------------
FROM python:3.12-slim

# ffmpeg: contact sheets and ffprobe for video shots. The old Visual QA image
# forgot this and video only ever worked on dev machines.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 1000 appuser

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    HOME=/home/appuser \
    PATH="/app/.venv/bin:$PATH"

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Dependencies first, so application edits do not invalidate the layer.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY backend/app ./app
COPY backend/scripts ./scripts
RUN uv sync --frozen --no-dev

COPY --from=frontend /build/dist ./static

RUN mkdir -p /app/.blobs && chown -R appuser:appuser /app

USER appuser

# Single worker: the pipeline is IO-bound on model calls and the SSE event bus
# is per-process, so extra workers would split subscribers across processes.
ENV PORT=8080
EXPOSE 8080
CMD ["sh", "-c", "uvicorn app.api.main:app --host 0.0.0.0 --port ${PORT} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
