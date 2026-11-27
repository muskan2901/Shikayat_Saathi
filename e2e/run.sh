#!/usr/bin/env bash
# End-to-end run: production frontend build + real backend on throwaway ports and database,
# driven by real Chrome. Never touches backend/data or the dev servers.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
API_PORT="${E2E_API_PORT:-8100}"
WEB_PORT="${E2E_WEB_PORT:-5180}"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/shikayat-e2e.XXXXXX")"
export E2E_ADMIN_PIN="${E2E_ADMIN_PIN:-$(python3 -c 'import secrets; print(f"{secrets.randbelow(10**6):06d}")')}"
export E2E_BASE_URL="http://127.0.0.1:${WEB_PORT}"
export E2E_API_URL="http://127.0.0.1:${API_PORT}"

for port in "$API_PORT" "$WEB_PORT"; do
  if lsof -ti ":$port" >/dev/null 2>&1; then
    echo "Port $port is in use. Stop whatever is using it or set E2E_API_PORT / E2E_WEB_PORT." >&2
    exit 1
  fi
done

pids=()
cleanup() {
  for pid in "${pids[@]:-}"; do pkill -TERM -P "$pid" 2>/dev/null || true; kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
  if [[ "${E2E_KEEP:-}" == "1" ]]; then echo "Logs kept in $WORK"; else rm -rf "$WORK"; fi
}
trap cleanup EXIT

[[ -d "$ROOT/e2e/node_modules" ]] || (cd "$ROOT/e2e" && npm install --no-fund --no-audit >/dev/null)

echo "Building frontend…"
(cd "$ROOT/frontend" && npm run build >"$WORK/build.log" 2>&1) || { cat "$WORK/build.log"; exit 1; }

echo "Starting backend on :${API_PORT} (database ${WORK}/e2e.db)…"
(
  cd "$ROOT/backend"
  DATABASE_URL="sqlite:///$WORK/e2e.db" ADMIN_PIN="$E2E_ADMIN_PIN" ADMIN_PIN_FILE="$WORK/.admin_pin" \
  TRUSTED_PROXIES="127.0.0.1,::1" SEED_ON_STARTUP=true \
  exec uv run uvicorn app.main:app --no-proxy-headers --host 127.0.0.1 --port "$API_PORT"
) >"$WORK/api.log" 2>&1 &
pids+=($!)

echo "Serving production build on :${WEB_PORT}…"
(
  cd "$ROOT/frontend"
  VITE_API_PROXY_TARGET="$E2E_API_URL" VITE_PORT="$WEB_PORT" exec npx vite preview
) >"$WORK/web.log" 2>&1 &
pids+=($!)

for _ in $(seq 1 60); do
  if curl -sf -m 2 "$E2E_BASE_URL/api/health" >/dev/null 2>&1; then break; fi
  sleep 0.5
done
if ! curl -sf -m 2 "$E2E_BASE_URL/api/health" >/dev/null; then
  echo "Servers did not start." >&2; tail -20 "$WORK/api.log" "$WORK/web.log" >&2; exit 1
fi

cd "$ROOT/e2e"
node --test --test-concurrency=1 --test-reporter=spec "tests/*.test.mjs"
