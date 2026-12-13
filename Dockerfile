# Multi-stage Docker image building the static React UI and serving via FastAPI
FROM node:20-slim AS web-builder
WORKDIR /app/web
COPY web/package.json web/package-lock.json* ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.11-slim AS runtime
WORKDIR /app
COPY pyproject.toml requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock
COPY src/ ./src/
COPY configs/ ./configs/
COPY docs/ ./docs/
COPY tests/topologies.md ./tests/topologies.md
COPY README.md ./
RUN pip install --no-cache-dir -e . --no-deps
COPY --from=web-builder /app/web/dist ./web/dist
COPY web/public/data ./web/public/data
EXPOSE 8000
CMD ["uvicorn", "twinguard.web.api:app", "--host", "0.0.0.0", "--port", "8000"]
