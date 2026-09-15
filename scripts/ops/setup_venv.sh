#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
BACKEND_DIR="${PROJECT_ROOT}/backend"
PYTHON_BIN="${VIVO_SGRNA_BOOTSTRAP_PYTHON:-$(command -v python3 || true)}"

if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
  printf '%s\n' \
    "Usage: ./scripts/ops/setup_venv.sh" \
    "Create/update backend/.venv, install backend dependencies, and run migrations." \
    "Environment: VIVO_SGRNA_BOOTSTRAP_PYTHON selects the Python used to create the venv."
  exit 0
fi

if [[ -z "${PYTHON_BIN}" || ! -x "${PYTHON_BIN}" ]]; then
  printf '%s\n' "python3 was not found; set VIVO_SGRNA_BOOTSTRAP_PYTHON." >&2
  exit 1
fi

if [[ ! -x "${BACKEND_DIR}/.venv/bin/python" ]]; then
  "${PYTHON_BIN}" -m venv "${BACKEND_DIR}/.venv"
fi

VENV_PYTHON="${BACKEND_DIR}/.venv/bin/python"
"${VENV_PYTHON}" -m pip install --upgrade pip setuptools wheel
"${VENV_PYTHON}" -m pip install -e "${BACKEND_DIR}[dev]"
"${VENV_PYTHON}" -m alembic -c "${BACKEND_DIR}/alembic.ini" upgrade head
"${VENV_PYTHON}" -c 'import fastapi, sqlalchemy, numpy, argon2; print("venv ready")'
printf 'Environment ready: %s\n' "${VENV_PYTHON}"
