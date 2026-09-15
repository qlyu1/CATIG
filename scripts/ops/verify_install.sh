#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
BACKEND_DIR="${PROJECT_ROOT}/backend"
PYTHON_BIN="${VIVO_SGRNA_PYTHON:-${BACKEND_DIR}/.venv/bin/python}"

if [[ ! -x "${PYTHON_BIN}" ]]; then
  PYTHON_BIN="$(command -v python3 || true)"
fi
if [[ -z "${PYTHON_BIN}" || ! -x "${PYTHON_BIN}" ]]; then
  printf '%s\n' "A usable Python executable was not found." >&2
  exit 1
fi

cd "${BACKEND_DIR}"
"${PYTHON_BIN}" -c 'import fastapi, sqlalchemy, numpy, argon2, typer, uvicorn; print("python dependencies: ok")'
"${PYTHON_BIN}" -m alembic -c alembic.ini current
"${PYTHON_BIN}" -m app.worker.main check
"${PYTHON_BIN}" "${PROJECT_ROOT}/scripts/verify_reference_data.py"
printf '%s\n' "installation verification: ok"
