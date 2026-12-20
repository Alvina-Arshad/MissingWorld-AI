# MissingWorld AI: one container. FastAPI serves the JSON API under /api and the built React app.
# Single-stage on purpose: some platforms (Deployxa) treat a separate Node build stage as a
# static site. Node is installed only to build the frontend and removed in the same layer.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    MW_STATIC_DIR=/app/frontend/dist PORT=8000

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

# Build the frontend (same-origin API: VITE_API_BASE empty), then drop Node and node_modules.
COPY frontend/ frontend/
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates gnupg \
 && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
 && apt-get install -y --no-install-recommends nodejs \
 && cd frontend && npm ci --no-audit --no-fund && VITE_API_BASE="" npm run build \
 && rm -rf node_modules src e2e public ~/.npm \
 && apt-get purge -y nodejs gnupg && apt-get autoremove -y && rm -rf /var/lib/apt/lists/* /etc/apt/sources.list.d/nodesource*

COPY backend/app backend/app
COPY datasets datasets
COPY benchmarks/ground_truth benchmarks/ground_truth

RUN useradd --create-home --uid 10001 mw && chown -R mw /app
USER mw
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD python -c "import urllib.request,os;urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/api/health',timeout=4)"
WORKDIR /app/backend
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
