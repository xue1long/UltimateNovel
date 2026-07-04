#!/usr/bin/env bash
# Novel-Fusion Web Monolith — Phase 4 W5 healthcheck
#
# Polls GET /healthz every 5s.  Exits 0 once the endpoint returns 200,
# exits 1 after MAX_ATTEMPTS consecutive failures.
#
# Usage:
#     ./scripts/healthcheck.sh [BASE_URL] [MAX_ATTEMPTS]
#
# Defaults:
#     BASE_URL      = http://localhost:8765
#     MAX_ATTEMPTS  = 12  (= 60s at 5s interval)

set -euo pipefail

BASE_URL="${1:-http://localhost:8765}"
MAX_ATTEMPTS="${2:-12}"
INTERVAL_S="${HEALTHCHECK_INTERVAL_S:-5}"
HEALTH_PATH="/healthz"

if ! command -v curl >/dev/null 2>&1; then
    echo "ERROR: curl is required but not on PATH" >&2
    exit 2
fi

attempt=0
while [ "$attempt" -lt "$MAX_ATTEMPTS" ]; do
    attempt=$((attempt + 1))
    if response=$(curl -fsS --max-time 3 "${BASE_URL}${HEALTH_PATH}" 2>/dev/null); then
        # /healthz returns {"status": "ok", "version": "..."} — accept any 200.
        if echo "$response" | grep -q '"status"[[:space:]]*:[[:space:]]*"ok"'; then
            echo "OK: $response (attempt ${attempt}/${MAX_ATTEMPTS})"
            exit 0
        fi
        echo "WARN: unexpected body: $response" >&2
    else
        echo "WARN: ${BASE_URL}${HEALTH_PATH} unreachable (attempt ${attempt}/${MAX_ATTEMPTS})" >&2
    fi
    sleep "$INTERVAL_S"
done

echo "FAIL: ${BASE_URL}${HEALTH_PATH} did not return 200 in $((MAX_ATTEMPTS * INTERVAL_S))s" >&2
exit 1