# Multi-stage build: React/Vite frontend + FastAPI Python backend
FROM node:22-slim AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LOCALMATRIX_DATA_DIR=/app/data \
    OLLAMA_BASE_URL=http://host.docker.internal:11434 \
    LOCALMATRIX_AIR_GAP=true

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r ./backend/requirements.txt

COPY backend/ ./backend/
COPY demo_docs/ ./demo_docs/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

VOLUME ["/app/data"]
EXPOSE 8420

WORKDIR /app/backend
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8420"]
