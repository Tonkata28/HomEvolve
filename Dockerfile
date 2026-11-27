# One image for Heroku: the web app (React) is built first, then served by the API (FastAPI).
# Built by Heroku from heroku.yml; locally: docker build -t homevolve .

# --- Stage 1: build the web app -----------------------------------------------------------
FROM node:24-slim AS web
WORKDIR /src
RUN corepack enable
# Package files first, so the install is cached while only source code changes.
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml tsconfig.base.json ./
COPY apps/mobile/package.json apps/mobile/
COPY packages/shared/package.json packages/shared/
RUN pnpm install --frozen-lockfile --filter "@homevolve/mobile..."
COPY packages/shared packages/shared
COPY apps/mobile apps/mobile
# Same address as the page: the API and the web app live on one server.
ENV VITE_API_URL=/api
RUN pnpm --filter @homevolve/shared build && pnpm --filter @homevolve/mobile build

# --- Stage 2: the API, which also serves the built web app ---------------------------------
FROM python:3.13-slim
# Heroku streams the release phase's output (the migrations) with curl.
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /bin/uv
WORKDIR /app/api
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --frozen --no-dev
COPY apps/api ./
COPY --from=web /src/apps/mobile/dist /app/web
ENV PATH="/app/api/.venv/bin:$PATH" WEB_DIST_DIR=/app/web APP_ENV=production
# Heroku gives the port in $PORT. --proxy-headers: Heroku's router ends HTTPS in front of us.
CMD exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-3000} --proxy-headers --forwarded-allow-ips="*"
