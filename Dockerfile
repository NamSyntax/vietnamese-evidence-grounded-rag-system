FROM docker.io/library/node:24-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS ui
WORKDIR /ui
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/public/favicon.svg public/
COPY frontend/src/ src/
RUN npm run build

FROM ghcr.io/astral-sh/uv:0.14.0@sha256:63f073253f2826c7776cfd6072c08003422c4ada0ed87c7edc734ad2358f2c7f AS uv
FROM docker.io/library/python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS base
WORKDIR /app

FROM base AS dependencies
COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN UV_PYTHON_DOWNLOADS=never uv sync --frozen --no-dev --no-cache --extra cache
COPY scripts/fetch_ocr.py scripts/
RUN python scripts/fetch_ocr.py /opt/tessdata

FROM base AS runtime
ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TESSDATA_PREFIX=/opt/tessdata \
    OMP_THREAD_LIMIT=1 \
    VEGRAG_DATA_DIR=/var/lib/vegrag
RUN groupadd -g 10001 vegrag && useradd --no-log-init -u 10001 -g vegrag --create-home vegrag \
    && install -d -m 0700 -o vegrag -g vegrag /var/lib/vegrag
COPY --from=dependencies /app/.venv /app/.venv
COPY --from=dependencies /opt/tessdata /opt/tessdata
COPY --from=ui /ui/dist frontend/dist/
COPY data/handbook.pdf data/
COPY src/ src/
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
