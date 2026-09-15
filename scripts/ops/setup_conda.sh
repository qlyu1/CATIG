#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
ENV_FILE="${PROJECT_ROOT}/backend/environment.yml"
CONDA_BIN="${VIVO_SGRNA_CONDA:-$(command -v conda || true)}"
ENV_NAME="${VIVO_SGRNA_CONDA_ENV:-vivo-sgrna-v2}"

if [[ "${1:-}" == "--help" || "${1:-}" == "-h" ]]; then
  printf '%s\n' \
    "Usage: ./scripts/ops/setup_conda.sh" \
    "Create/update the Conda environment, install the backend, and run migrations." \
    "Environment: VIVO_SGRNA_CONDA and VIVO_SGRNA_CONDA_ENV override conda executable/name."
  exit 0
fi

if [[ -z "${CONDA_BIN}" ]]; then
  printf '%s\n' "conda was not found; set VIVO_SGRNA_CONDA." >&2
  exit 1
fi

"${CONDA_BIN}" env update --name "${ENV_NAME}" --file "${ENV_FILE}" --prune
"${CONDA_BIN}" run --name "${ENV_NAME}" python -m pip install -e "${PROJECT_ROOT}/backend[dev]"
"${CONDA_BIN}" run --name "${ENV_NAME}" python -m alembic -c "${PROJECT_ROOT}/backend/alembic.ini" upgrade head
"${CONDA_BIN}" run --name "${ENV_NAME}" python -c 'import fastapi, sqlalchemy, numpy, argon2; print("conda ready")'
printf 'Environment ready: conda:%s\n' "${ENV_NAME}"
