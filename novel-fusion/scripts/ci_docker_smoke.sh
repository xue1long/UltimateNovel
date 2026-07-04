#!/usr/bin/env bash
# Novel-Fusion CI docker smoke test (V1.8 — Gate #3 fix)
#
# Three-step verification that V1.7 Gate #3 (docker_image_smoke) is now
# scriptable end-to-end on a host with a docker daemon:
#
#   1. Build   — `docker build` the multi-stage web-monolith image
#   2. Run     — start the container detached on host port 8765
#   3. Probe   — GET /healthz, expect 200 + JSON {status:"ok"}
#
# After the probe the container is stopped and the image size is printed.
# Exit code is 0 when the probe succeeds, non-zero otherwise.
#
# Usage:
#     bash scripts/ci_docker_smoke.sh
#
# Environment overrides:
#     IMAGE_TAG          default: novel-fusion-ci-smoke
#     CONTAINER_NAME     default: novel-fusion-test
#     HOST_PORT          default: 8765
#     CONTAINER_PORT     default: 8765
#     BOOT_WAIT_S        default: 5   (seconds to wait before /healthz)
#     MAX_IMAGE_BYTES    default: 1610612736  (1.5 GiB hard cap, ADR-0022 §7 R2)
#     FIXTURE_PATH       default: scripts/__fixtures__/web-monolith/docker_smoke.json
#
# Constraints:
#   - `set -euo pipefail` so any failure aborts the script.
#   - The script does NOT touch any file outside the build context.
#   - On a host without a docker daemon, the script intentionally fails
#     early (see `docker info` guard) — local Windows runners fall into
#     that bucket.  The script's absence-of-daemon branch is what the
#     V1.7 baseline marked as "environment-skipped"; this script is
#     the V1.8 fix.

set -euo pipefail

# Resolve repo root regardless of where the script is invoked from.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

IMAGE_TAG="${IMAGE_TAG:-novel-fusion-ci-smoke}"
CONTAINER_NAME="${CONTAINER_NAME:-novel-fusion-test}"
HOST_PORT="${HOST_PORT:-8765}"
CONTAINER_PORT="${CONTAINER_PORT:-8765}"
BOOT_WAIT_S="${BOOT_WAIT_S:-5}"
# 1.5 GiB hard cap from ADR-0022 §7 R2.
MAX_IMAGE_BYTES="${MAX_IMAGE_BYTES:-1610612736}"
FIXTURE_PATH="${FIXTURE_PATH:-${REPO_ROOT}/scripts/__fixtures__/web-monolith/docker_smoke.json}"

log() { printf '[ci-docker-smoke] %s\n' "$*"; }
fail() { printf '[ci-docker-smoke] FAIL: %s\n' "$*" >&2; exit 1; }

# ── Guard 1: docker daemon must be reachable ────────────────────────────────
if ! command -v docker >/dev/null 2>&1; then
  fail "docker CLI not on PATH; install docker or run on a CI runner with the daemon enabled."
fi

if ! docker info >/dev/null 2>&1; then
  fail "docker daemon unreachable.  Known limitation: local Windows runners in this repo don't ship docker; run this script on a Linux CI worker."
fi

# ── Guard 2: Dockerfile must exist ──────────────────────────────────────────
DOCKERFILE="${REPO_ROOT}/packages/web-monolith/Dockerfile"
if [[ ! -f "${DOCKERFILE}" ]]; then
  fail "Dockerfile not found at ${DOCKERFILE}"
fi

# ── Guard 3: build context size budget (ADR-0022 §7 R2) ────────────────────
# Build context = the monorepo root (because the Dockerfile references
# `packages/...`).  We hard-cap at 200 MB so docker does not push a
# multi-GB tarball through the buildkit layer.
CONTEXT_SIZE_BYTES=$(du -sb "${REPO_ROOT}" 2>/dev/null | awk '{print $1}')
if [[ -z "${CONTEXT_SIZE_BYTES}" ]]; then
  fail "could not measure build context size at ${REPO_ROOT}"
fi
CONTEXT_SIZE_MB=$((CONTEXT_SIZE_BYTES / 1024 / 1024))
log "build context size: ${CONTEXT_SIZE_MB} MB (budget: < 200 MB)"
if (( CONTEXT_SIZE_BYTES > 200 * 1024 * 1024 )); then
  fail "build context ${CONTEXT_SIZE_MB} MB exceeds 200 MB budget; check .dockerignore"
fi

# ── Step 1: build ──────────────────────────────────────────────────────────
log "building image ${IMAGE_TAG} from ${DOCKERFILE}"
docker build \
  -t "${IMAGE_TAG}" \
  -f "${DOCKERFILE}" \
  "${REPO_ROOT}"

# ── Step 1.5: size budget check ────────────────────────────────────────────
# `docker images --format '{{.Size}}'` prints human-readable units like
# "1.2GB"; we re-derive the byte count with `docker image inspect` so the
# threshold check is exact.
IMAGE_BYTES=$(docker image inspect "${IMAGE_TAG}" --format='{{.Size}}')
if [[ -z "${IMAGE_BYTES}" || "${IMAGE_BYTES}" == "0" ]]; then
  fail "could not read built image size for ${IMAGE_TAG}"
fi
IMAGE_MB=$((IMAGE_BYTES / 1024 / 1024))
log "built image size: ${IMAGE_MB} MB (budget: < $((MAX_IMAGE_BYTES / 1024 / 1024)) MB)"

if (( IMAGE_BYTES > MAX_IMAGE_BYTES )); then
  docker image rm "${IMAGE_TAG}" >/dev/null 2>&1 || true
  fail "image ${IMAGE_MB} MB exceeds 1.5 GB cap (ADR-0022 §7 R2)"
fi

# ── Step 2: run ────────────────────────────────────────────────────────────
# Make sure the test container name is free.
docker rm -f "${CONTAINER_NAME}" >/dev/null 2>&1 || true

log "starting container ${CONTAINER_NAME} on host port ${HOST_PORT}"
docker run --rm -d \
  --name "${CONTAINER_NAME}" \
  -p "${HOST_PORT}:${CONTAINER_PORT}" \
  "${IMAGE_TAG}"

cleanup() {
  local exit_code=$?
  docker stop "${CONTAINER_NAME}" >/dev/null 2>&1 || true
  docker rm -f "${CONTAINER_NAME}" >/dev/null 2>&1 || true
  exit "${exit_code}"
}
trap cleanup EXIT INT TERM

# ── Step 3: probe /healthz ─────────────────────────────────────────────────
log "waiting ${BOOT_WAIT_S}s for uvicorn to boot"
sleep "${BOOT_WAIT_S}"

HEALTH_URL="http://localhost:${HOST_PORT}/healthz"
HEALTH="$(curl -fsS --max-time 10 "${HEALTH_URL}" || echo 'FAIL')"
log "healthz response: ${HEALTH}"

# Validate the JSON contract minimally — the live response is
# `{"status":"ok","version":"0.1.0a2"}` per web_monolith.main.
if [[ "${HEALTH}" == "FAIL" ]]; then
  fail "/healthz probe failed at ${HEALTH_URL}"
fi
if ! printf '%s' "${HEALTH}" | grep -q '"status":"ok"'; then
  fail "/healthz did not return expected JSON (status:ok): ${HEALTH}"
fi

# ── Optional: validate against the golden fixture (if present) ─────────────
if [[ -f "${FIXTURE_PATH}" ]]; then
  log "fixture present at ${FIXTURE_PATH}; asserting max_image_bytes <= ${MAX_IMAGE_BYTES}"
  FIXTURE_MAX_BYTES=$(grep -o '"max_image_bytes"[[:space:]]*:[[:space:]]*[0-9]*' "${FIXTURE_PATH}" \
                      | head -n1 | grep -o '[0-9]*$' || true)
  if [[ -n "${FIXTURE_MAX_BYTES}" ]] && (( IMAGE_BYTES > FIXTURE_MAX_BYTES )); then
    fail "image ${IMAGE_MB} MB exceeds fixture cap ${FIXTURE_MAX_BYTES} bytes"
  fi
fi

log "OK — image ${IMAGE_MB} MB, /healthz returned ${HEALTH}"
exit 0