# syntax=docker/dockerfile:1
# Single-container NeuronForce demo: Next.js + FastAPI + LangGraph agent + SQLite (seeded) behind Caddy.

# ---- 1. Frontend build ----
FROM node:20-slim AS frontend-build
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ .
# Same-origin API: Caddy routes /api/* to FastAPI. Firebase/Google SSO is left unconfigured on purpose;
# the login page's one-click demo accounts are used instead.
ENV NEXT_PUBLIC_API_URL=/api \
    NEXT_PUBLIC_BACKEND_URL= \
    NEXT_TELEMETRY_DISABLED=1 \
    BUILD_STANDALONE=true
RUN npm run build

# ---- 2. Runtime ----
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates gnupg \
    && rm -rf /var/lib/apt/lists/*

# Node runtime (for the Next.js standalone server)
COPY --from=node:20-slim /usr/local/bin/node /usr/local/bin/node

# Caddy (static binary)
COPY --from=caddy:2 /usr/bin/caddy /usr/local/bin/caddy

WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
COPY agents/requirements.txt /app/agents/requirements.txt
# langgraph-cli[inmem] is a dev-server tool and is not needed at runtime, so only backend requirements are installed.
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

# agents/ must sit next to backend/ (the backend adds the repo root to sys.path)
COPY backend/ /app/backend/
COPY agents/ /app/agents/
COPY --from=frontend-build /build/.next/standalone /app/frontend
COPY --from=frontend-build /build/.next/static /app/frontend/.next/static
COPY --from=frontend-build /build/public /app/frontend/public
COPY deploy/Caddyfile /app/Caddyfile
COPY deploy/start.sh /app/start.sh

# Non-root user (uid 1000 is what Hugging Face Spaces runs as)
RUN useradd -m -u 1000 user && mkdir -p /app/data && chown -R user:user /app
USER user

# Safe demo defaults; secrets (OPENROUTER_API_KEY, ...) are injected at runtime by the platform, never baked in.
ENV ENVIRONMENT=development \
    DEBUG=false \
    OPENROUTER_MODEL=openai/gpt-4o-mini \
    PORT=7860 \
    DATA_DIR=/app/data \
    PYTHONUNBUFFERED=1

EXPOSE 7860
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s CMD curl -fsS http://127.0.0.1:${PORT}/api/health || exit 1
CMD ["/app/start.sh"]
