FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_NO_CACHE=1 \
    SENTRA_DATA_DIR=/var/data \
    PORT=8000

RUN pip install --no-cache-dir uv

WORKDIR /app/apps/api
COPY apps/api/pyproject.toml apps/api/uv.lock ./
COPY apps/api/src ./src
COPY apps/api/fixtures ./fixtures
COPY apps/api/manifests ./manifests
COPY apps/api/examples ./examples

RUN uv sync --frozen --no-dev
RUN mkdir -p /var/data /tmp/sentra-data && chmod -R 1777 /var/data /tmp/sentra-data

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
  CMD [".venv/bin/python", "-c", "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/health', timeout=2)"]

CMD ["sh", "-c", "exec .venv/bin/uvicorn sentra_api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
