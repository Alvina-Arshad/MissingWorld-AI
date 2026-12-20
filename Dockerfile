# MissingWorld AI — one container: FastAPI backend serving the built React frontend.
# Works on any Docker host that sets PORT (Render, Cloud Run, Fly.io, Railway, docker run).

# Stage 1: build the frontend
FROM node:22-alpine AS web
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# Same-origin API: the SPA calls /api on the host that served it.
ENV VITE_API_BASE=""
RUN npm run build

# Stage 2: Python runtime (no Node, no build tools)
FROM python:3.12-slim AS app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    MW_STATIC_DIR=/app/frontend/dist PORT=8000
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt
COPY backend/app backend/app
COPY datasets datasets
COPY benchmarks/ground_truth benchmarks/ground_truth
COPY benchmarks/results benchmarks/results
COPY benchmarks/data benchmarks/data
COPY --from=web /src/frontend/dist frontend/dist
RUN useradd --create-home --uid 10001 mw && chown -R mw /app
USER mw
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/api/health',timeout=4)"
WORKDIR /app/backend
# Bind to all interfaces and honour the platform's PORT (Render sets it, default 10000).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
