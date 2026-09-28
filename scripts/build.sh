#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

TAG="${VIVO_SGRNA_IMAGE_TAG:-latest}"
REGISTRY="${VIVO_SGRNA_REGISTRY-crpi-d7tubu0e345ls62u.cn-chengdu.personal.cr.aliyuncs.com}"
BACKEND_NAME="${VIVO_SGRNA_BACKEND_IMAGE_NAME:-leeoluo/vivo-sgrna-backend}"
FRONTEND_NAME="${VIVO_SGRNA_FRONTEND_IMAGE_NAME:-leeoluo/vivo-sgrna-frontend}"
PLATFORM="${VIVO_SGRNA_BUILD_PLATFORM:-linux/amd64}"
PUSH=0
NO_CACHE=0

usage() {
  printf '%s\n' \
    "Usage: ./scripts/build.sh [options]" \
    "" \
    "Build the backend and frontend production images." \
    "By default images are built locally and are not pushed." \
    "" \
    "Options:" \
    "  --push                 Push both images after a successful build." \
    "  --tag TAG              Image tag (default: ${TAG})." \
    "  --registry REGISTRY    Registry prefix (default: ${REGISTRY}); use '' for none." \
    "  --backend-name NAME    Backend repository name (default: ${BACKEND_NAME})." \
    "  --frontend-name NAME   Frontend repository name (default: ${FRONTEND_NAME})." \
    "  --platform PLATFORM    Target platform: linux/amd64 or linux/arm64 (default: ${PLATFORM})." \
    "  --no-cache             Disable Docker build cache." \
    "  -h, --help             Show this help."
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --push)
      PUSH=1
      ;;
    --tag)
      [[ $# -ge 2 ]] || { printf '%s\n' "--tag requires a value" >&2; exit 2; }
      TAG="$2"
      shift
      ;;
    --registry)
      [[ $# -ge 2 ]] || { printf '%s\n' "--registry requires a value" >&2; exit 2; }
      REGISTRY="${2%/}"
      shift
      ;;
    --backend-name)
      [[ $# -ge 2 ]] || { printf '%s\n' "--backend-name requires a value" >&2; exit 2; }
      BACKEND_NAME="$2"
      shift
      ;;
    --frontend-name)
      [[ $# -ge 2 ]] || { printf '%s\n' "--frontend-name requires a value" >&2; exit 2; }
      FRONTEND_NAME="$2"
      shift
      ;;
    --platform)
      [[ $# -ge 2 ]] || { printf '%s\n' "--platform requires a value" >&2; exit 2; }
      PLATFORM="$2"
      shift
      ;;
    --no-cache)
      NO_CACHE=1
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

REGISTRY="${REGISTRY%/}"

if [[ "${PLATFORM}" != "linux/amd64" && "${PLATFORM}" != "linux/arm64" ]]; then
  printf '%s\n' "--platform must be linux/amd64 or linux/arm64." >&2
  exit 2
fi

has_crispritz_source() {
  local source_file
  for source_file in LICENSE sourceCode/CRISPRofiler/{main,profiling,guide_searching,pam_searching,pre_computation,reading,analysis}.cpp sourceCode/CRISPRofiler/include/crispritz.h; do
    [[ -f "${PROJECT_ROOT}/$1/${source_file}" ]] || return 1
  done
}

CRISPRITZ_SOURCE_DIR=""
for source_dir in raw-data/crispritz/2.6.6/tool reference-data/offtarget/crispritz/2.6.6/tool; do
  if has_crispritz_source "${source_dir}"; then
    CRISPRITZ_SOURCE_DIR="${source_dir}"
    break
  fi
done
if [[ -z "${CRISPRITZ_SOURCE_DIR}" ]]; then
  printf '%s\n' "CRISPRitz build inputs are missing from raw-data and reference-data. From the project root, run:" \
    "python3 scripts/download_reference_data.py --group tools" >&2
  exit 1
fi

if ! command -v docker >/dev/null 2>&1; then
  printf '%s\n' "docker was not found in PATH." >&2
  exit 1
fi
if [[ ! "${TAG}" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$ ]]; then
  printf '%s\n' "Invalid image tag: ${TAG}" >&2
  exit 2
fi
if [[ ! "${BACKEND_NAME}" =~ ^[a-z0-9][a-z0-9._/-]*$ || ! "${FRONTEND_NAME}" =~ ^[a-z0-9][a-z0-9._/-]*$ ]]; then
  printf '%s\n' "Image names must use lowercase registry/repository characters." >&2
  exit 2
fi

image_ref() {
  local name="$1"
  if [[ -n "${REGISTRY}" ]]; then
    printf '%s/%s:%s\n' "${REGISTRY}" "${name}" "${TAG}"
  else
    printf '%s:%s\n' "${name}" "${TAG}"
  fi
}

BACKEND_IMAGE="$(image_ref "${BACKEND_NAME}")"
FRONTEND_IMAGE="$(image_ref "${FRONTEND_NAME}")"

build_image() {
  local image="$1"
  local dockerfile="$2"
  local -a command=(docker build --platform "${PLATFORM}")
  if [[ "${NO_CACHE}" == "1" ]]; then
    command+=(--no-cache)
  fi
  if [[ "${dockerfile}" == "deploy/backend.Dockerfile" ]]; then
    command+=(--build-arg "CRISPRITZ_SOURCE_DIR=${CRISPRITZ_SOURCE_DIR}")
  fi
  command+=(-f "${dockerfile}" -t "${image}" .)
  "${command[@]}"
}

cd "${PROJECT_ROOT}"
printf 'Target platform: %s\n' "${PLATFORM}"
printf 'CRISPRitz source: %s\n' "${CRISPRITZ_SOURCE_DIR}"
printf 'Building %s\n' "${BACKEND_IMAGE}"
build_image "${BACKEND_IMAGE}" deploy/backend.Dockerfile
printf 'Building %s\n' "${FRONTEND_IMAGE}"
build_image "${FRONTEND_IMAGE}" deploy/frontend.Dockerfile

if [[ "${PUSH}" == "1" ]]; then
  printf 'Pushing %s\n' "${BACKEND_IMAGE}"
  docker push "${BACKEND_IMAGE}"
  printf 'Pushing %s\n' "${FRONTEND_IMAGE}"
  docker push "${FRONTEND_IMAGE}"
else
  printf '%s\n' "Images were built locally; no push was requested."
fi

printf '%s\n' "Image references:"
if [[ -n "${REGISTRY}" ]]; then
  printf '  VIVO_SGRNA_BACKEND_IMAGE=%s/%s\n' "${REGISTRY}" "${BACKEND_NAME}"
  printf '  VIVO_SGRNA_FRONTEND_IMAGE=%s/%s\n' "${REGISTRY}" "${FRONTEND_NAME}"
else
  printf '  VIVO_SGRNA_BACKEND_IMAGE=%s\n' "${BACKEND_NAME}"
  printf '  VIVO_SGRNA_FRONTEND_IMAGE=%s\n' "${FRONTEND_NAME}"
fi
printf '  VIVO_SGRNA_IMAGE_TAG=%s\n' "${TAG}"
