#!/usr/bin/env bash
set -eu
test "$STITCHAI_ENV" = test
test "${STITCHAI_PROVIDER:-local}" = local
mkdir -p "${STITCHAI_ROOT:?Use disposable storage}"
export STITCHAI_ROOT=$(mktemp -d "$STITCHAI_ROOT/browser.XXXXXXXX")
export STUDIO_BROWSER_TEST=$(python -c 'import secrets;print(secrets.token_hex(16))')
export STITCHAI_REQUESTS_PER_MINUTE=500
mkdir -p outputs/phase12.1
if [[ ${STUDIO_PERF:-0} == 1 ]]; then python scripts/scene121.py; fi
python scripts/browser12.py &
python -m stitchai_api.worker &
python -m celery -A stitchai_api.worker:app worker -c 1 --without-gossip --without-mingle -l WARNING &
trap 'kill $(jobs -pr) 2>/dev/null || true' EXIT
cd apps/web
node node_modules/next/dist/bin/next start -H 127.0.0.1 &
for i in {1..60}; do
 if curl -fs http://127.0.0.1:8000/ready && curl -fs http://127.0.0.1:3000/ >/dev/null; then break; fi
 sleep .5
done
if [[ ${STUDIO_PERF:-0} == 1 ]]; then node e2e/sustained.mjs; else npm run e2e; fi
