# Multi-stage image: build the React UI, then serve it from FastAPI.
FROM node:20-alpine AS frontend-build
WORKDIR /app/frontend
COPY frontend/package*.json ./
# package-lock.json must be regenerated after the v2 dependency changes (see CHANGELOG); until then fall back to npm install
RUN if [ -f package-lock.json ]; then npm ci; else npm install --no-audit --no-fund; fi
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    RESOLVEAI_DATA_DIR=/app/data \
    RESOLVEAI_LOG_FORMAT=json
WORKDIR /app
COPY backend/requirements.txt ./backend/requirements.txt
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir -r backend/requirements.txt
COPY backend/app ./backend/app
COPY backend/benchmark ./backend/benchmark
COPY --from=frontend-build /app/frontend/dist ./frontend/dist
RUN mkdir -p /app/data && useradd --create-home --uid 10001 resolveai \
    && chown -R resolveai:resolveai /app
USER resolveai
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)" || exit 1
CMD ["uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
