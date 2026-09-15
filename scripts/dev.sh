#!/usr/bin/env bash

set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
BACKEND_DIR="${PROJECT_ROOT}/backend"

MODE="all"
RUN_MIGRATIONS=1
RELOAD=""
PYTHON_OVERRIDE=""
API_HOST_OVERRIDE=""
API_PORT_OVERRIDE=""
PACKAGE_MANAGER="${VIVO_SGRNA_PACKAGE_MANAGER:-venv}"

usage() {
  printf '%s\n' \
    "Usage: ./scripts/dev.sh [setup|all|api|worker] [options]" \
    "" \
    "Modes:" \
    "  all             Start the FastAPI server and Design Worker (default)." \
    "  api             Start only the FastAPI server." \
    "  worker          Start only the Design Worker." \
    "  setup           Create/update the selected Python environment." \
    "" \
    "Options:" \
    "  --reload        Enable Uvicorn auto-reload." \
    "  --no-reload     Disable Uvicorn auto-reload." \
    "  --no-migrate    Skip Alembic migrations before startup." \
    "  --python PATH   Use an explicit Python executable." \
    "  --host HOST     Override API bind host (default: 127.0.0.1)." \
    "  --port PORT     Override API port (default: 8000)." \
    "  --venv          Use backend/.venv for setup (default)." \
    "  --conda         Use the Conda environment from environment.yml for setup." \
    "  -h, --help      Show this help message." \
    "" \
    "Environment:" \
    "  VIVO_SGRNA_PYTHON       Explicit Python executable." \
    "  VIVO_SGRNA_API_HOST     API host (default: 127.0.0.1)." \
    "  VIVO_SGRNA_API_PORT     API port (default: 8000)." \
    "  VIVO_SGRNA_ENVIRONMENT  Enables reload by default when set to development."
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    setup|all|api|worker)
      MODE="$1"
      ;;
    --reload)
      RELOAD=1
      ;;
    --no-reload)
      RELOAD=0
      ;;
    --no-migrate)
      RUN_MIGRATIONS=0
      ;;
    --python)
      [[ $# -ge 2 ]] || { printf '%s\n' "--python requires a path" >&2; exit 2; }
      PYTHON_OVERRIDE="$2"
      shift
      ;;
    --host)
      [[ $# -ge 2 ]] || { printf '%s\n' "--host requires a value" >&2; exit 2; }
      API_HOST_OVERRIDE="$2"
      shift
      ;;
    --port)
      [[ $# -ge 2 ]] || { printf '%s\n' "--port requires a value" >&2; exit 2; }
      API_PORT_OVERRIDE="$2"
      shift
      ;;
    --venv)
      PACKAGE_MANAGER="venv"
      ;;
    --conda)
      PACKAGE_MANAGER="conda"
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      printf 'Unknown argument: %s\n\n' "$1" >&2
      usage >&2
      exit 2
      ;;
  esac
  shift
done

if [[ "${MODE}" == "setup" ]]; then
  case "${PACKAGE_MANAGER}" in
    venv)
      BOOTSTRAP_PYTHON="${PYTHON_OVERRIDE:-${VIVO_SGRNA_BOOTSTRAP_PYTHON:-$(command -v python3 || true)}}"
      if [[ -z "${BOOTSTRAP_PYTHON}" || ! -x "${BOOTSTRAP_PYTHON}" ]]; then
        printf '%s\n' "python3 was not found; set VIVO_SGRNA_BOOTSTRAP_PYTHON." >&2
        exit 1
      fi
      if [[ ! -x "${BACKEND_DIR}/.venv/bin/python" ]]; then
        "${BOOTSTRAP_PYTHON}" -m venv "${BACKEND_DIR}/.venv"
      fi
      SETUP_PYTHON="${BACKEND_DIR}/.venv/bin/python"
      "${SETUP_PYTHON}" -m pip install -e "${BACKEND_DIR}[dev]"
      ;;
    conda)
      CONDA_BIN="${VIVO_SGRNA_CONDA:-$(command -v conda || true)}"
      CONDA_ENV="${VIVO_SGRNA_CONDA_ENV:-vivo-sgrna-v2}"
      if [[ -z "${CONDA_BIN}" ]]; then
        printf '%s\n' "conda was not found; set VIVO_SGRNA_CONDA." >&2
        exit 1
      fi
      "${CONDA_BIN}" env update --name "${CONDA_ENV}" --file "${BACKEND_DIR}/environment.yml" --prune
      "${CONDA_BIN}" run --name "${CONDA_ENV}" python -m pip install -e "${BACKEND_DIR}[dev]"
      SETUP_PYTHON="${CONDA_BIN} run --name ${CONDA_ENV} python"
      ;;
    *)
      printf '%s\n' "Unsupported package manager: ${PACKAGE_MANAGER} (use venv or conda)." >&2
      exit 2
      ;;
  esac
  printf 'Applying database migrations...\n'
  if [[ "${PACKAGE_MANAGER}" == "venv" ]]; then
    (cd "${BACKEND_DIR}" && "${SETUP_PYTHON}" -m alembic -c alembic.ini upgrade head)
  else
    "${CONDA_BIN}" run --name "${CONDA_ENV}" python -m alembic -c "${BACKEND_DIR}/alembic.ini" upgrade head
  fi
  printf 'Development environment is ready.\n'
  exit 0
fi

select_python() {
  local candidate
  if [[ -n "${PYTHON_OVERRIDE}" ]]; then
    printf '%s\n' "${PYTHON_OVERRIDE}"
    return
  fi
  if [[ -n "${VIVO_SGRNA_PYTHON:-}" ]]; then
    printf '%s\n' "${VIVO_SGRNA_PYTHON}"
    return
  fi
  for candidate in \
    "${VIRTUAL_ENV:-}/bin/python" \
    "${CONDA_PREFIX:-}/bin/python" \
    "${BACKEND_DIR}/.venv/bin/python" \
    "$(command -v python3 || true)"; do
    if [[ -x "${candidate}" ]] && "${candidate}" -c 'import aiosqlite, alembic, argon2, fastapi, numpy, sqlalchemy, typer, uvicorn' >/dev/null 2>&1; then
      printf '%s\n' "${candidate}"
      return
    fi
  done
}

PYTHON_BIN="$(select_python)"
if [[ -z "${PYTHON_BIN}" || ! -x "${PYTHON_BIN}" ]]; then
  printf '%s\n' \
    "A usable Python environment was not found." \
    "Create backend/.venv, activate the Conda environment, or set VIVO_SGRNA_PYTHON." >&2
  exit 1
fi

cd "${BACKEND_DIR}"

if ! "${PYTHON_BIN}" -c 'import aiosqlite, alembic, argon2, fastapi, numpy, sqlalchemy, typer, uvicorn' >/dev/null 2>&1; then
  printf '%s\n' \
    "Backend dependencies are missing from: ${PYTHON_BIN}" \
    "Install them with: ${PYTHON_BIN} -m pip install -e '${BACKEND_DIR}[dev]'" >&2
  exit 1
fi

CONFIG_DEFAULTS="$("${PYTHON_BIN}" -c 'from app.settings import Settings; s = Settings(); print(s.api_host); print(s.api_port); print(s.environment); print(s.reference_data_dir); print(s.runtime_dir)')"
{ read -r CONFIG_HOST; read -r CONFIG_PORT; read -r APP_ENVIRONMENT; read -r NATIVE_REFERENCE_ROOT; read -r NATIVE_RUNTIME_ROOT; } <<< "${CONFIG_DEFAULTS}"
API_HOST="${API_HOST_OVERRIDE:-${CONFIG_HOST}}"
API_PORT="${API_PORT_OVERRIDE:-${CONFIG_PORT}}"

if [[ ! "${API_PORT}" =~ ^[0-9]+$ ]] || (( API_PORT < 1 || API_PORT > 65535 )); then
  printf '%s\n' "API port must be an integer between 1 and 65535: ${API_PORT}" >&2
  exit 2
fi

if [[ -z "${RELOAD}" ]]; then
  if [[ "${APP_ENVIRONMENT}" == "development" ]]; then
    RELOAD=1
  else
    RELOAD=0
  fi
fi

if [[ "${RUN_MIGRATIONS}" == "1" ]]; then
  printf 'Applying database migrations...\n'
  "${PYTHON_BIN}" -m alembic -c alembic.ini upgrade head
fi

if [[ "${MODE}" != "api" ]]; then
  printf 'Checking Worker dependencies...\n'
  "${PYTHON_BIN}" -m app.worker.main check
  printf 'Preparing native off-target search (cached by source version)...\n'
  "${PYTHON_BIN}" -m app.design.native.build \
    --source "${NATIVE_REFERENCE_ROOT}/offtarget/crispritz/2.6.6/tool/sourceCode/CRISPRofiler" \
    --cache "${NATIVE_RUNTIME_ROOT}/native"
fi

API_COMMAND=(
  "${PYTHON_BIN}" -m uvicorn app.main:app
  --host "${API_HOST}"
  --port "${API_PORT}"
)
if [[ "${RELOAD}" == "1" ]]; then
  API_COMMAND+=(--reload)
fi

WORKER_COMMAND=("${PYTHON_BIN}" -m app.worker.main run)

if [[ "${MODE}" == "api" ]]; then
  printf 'Starting API at http://%s:%s\n' "${API_HOST}" "${API_PORT}"
  exec "${API_COMMAND[@]}"
fi

if [[ "${MODE}" == "worker" ]]; then
  printf 'Starting Design Worker...\n'
  exec "${WORKER_COMMAND[@]}"
fi

API_PID=""
WORKER_PID=""

stop_processes() {
  local process_id
  for process_id in "${API_PID}" "${WORKER_PID}"; do
    if [[ -n "${process_id}" ]] && kill -0 "${process_id}" 2>/dev/null; then
      kill "${process_id}" 2>/dev/null || true
    fi
  done
  for process_id in "${API_PID}" "${WORKER_PID}"; do
    if [[ -n "${process_id}" ]]; then
      wait "${process_id}" 2>/dev/null || true
    fi
  done
}

trap stop_processes EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

printf 'Starting API at http://%s:%s\n' "${API_HOST}" "${API_PORT}"
"${API_COMMAND[@]}" &
API_PID=$!

printf 'Starting Design Worker...\n'
"${WORKER_COMMAND[@]}" &
WORKER_PID=$!

while kill -0 "${API_PID}" 2>/dev/null && kill -0 "${WORKER_PID}" 2>/dev/null; do
  sleep 1
done

if ! kill -0 "${API_PID}" 2>/dev/null; then
  wait "${API_PID}"
  exit $?
fi

wait "${WORKER_PID}"
