#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
API_DIR="${ROOT_DIR}/apps/api"
WEB_DIR="${ROOT_DIR}/apps/web"

if [ ! -x "${API_DIR}/.venv/bin/uvicorn" ]; then
  echo "Missing ${API_DIR}/.venv/bin/uvicorn. Run: uv --directory apps/api sync --frozen" >&2
  exit 1
fi
if [ ! -d "${WEB_DIR}/node_modules" ]; then
  echo "Missing ${WEB_DIR}/node_modules. Run: cd apps/web && npm ci" >&2
  exit 1
fi

export SENTRA_DATA_DIR="${SENTRA_DATA_DIR:-${API_DIR}/data}"
export SENTRA_AUTO_SEED_DEMO="${SENTRA_AUTO_SEED_DEMO:-true}"
export SENTRA_AUTO_SEED_PRICES="${SENTRA_AUTO_SEED_PRICES:-true}"
export SENTRA_API_ORIGIN="${SENTRA_API_ORIGIN:-http://127.0.0.1:8000}"
export SENTRA_CORS_ORIGINS="${SENTRA_CORS_ORIGINS:-http://127.0.0.1:3000,http://localhost:3000}"
export SENTRA_API_ACCESS_TOKEN="${SENTRA_API_ACCESS_TOKEN:-sentra-local-dev-bearer-token-32chars}"
export SENTRA_BACKEND_ACCESS_TOKEN="${SENTRA_BACKEND_ACCESS_TOKEN:-${SENTRA_API_ACCESS_TOKEN}}"

mkdir -p "${SENTRA_DATA_DIR}"

cleanup() {
  if [ -n "${API_PID:-}" ]; then
    kill "${API_PID}" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

echo "Starting Sentra FastAPI on http://127.0.0.1:8000 (data: ${SENTRA_DATA_DIR})..."
(
  cd "${API_DIR}"
  exec .venv/bin/uvicorn sentra_api.main:app --host 127.0.0.1 --port 8000
) &
API_PID=$!

echo "Starting Sentra Next.js workspace on http://127.0.0.1:3000..."
cd "${WEB_DIR}"
exec npm run dev -- --hostname 127.0.0.1 --port 3000
