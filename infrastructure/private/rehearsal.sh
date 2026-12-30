#!/usr/bin/env bash
# rehearsal.sh   starts the whole private stack on Linux with throwaway values and stops it.
# It needs Docker with Compose 2.24 or newer, openssl and curl, and a copy of the source
# without a file .env.staging and without infrastructure/private/certs.
# The Supabase address is invented and never reached. So this proves containers, TLS,
# limits, migration, health, the closed entrance and the database backup. It proves
# nothing about signing in, about the bucket or about a finished job.
set -euo pipefail
cd "$(dirname "$0")/../.."
[ ! -e .env.staging ] || { echo ".env.staging exists. Use another copy of the source." >&2; exit 1; }
[ ! -e infrastructure/private/certs ] || { echo "certs exists. Use another copy of the source." >&2; exit 1; }
name=stitchai-rehearsal
host=stitchai.internal
work="$(mktemp -d)"
stack() { docker compose -p "$name" --env-file .env.staging -f compose.staging.yaml -f compose.private.yaml "$@"; }
finish() {
  code=$?
  set +e
  if [ "$code" != 0 ]; then
    stack ps -a
    stack logs --no-color --tail 40
    # GitHub shows this line to everyone. The log needs an account.
    echo "::error::The rehearsal stopped after: $last"
  fi
  # Only this rehearsal has this project name, so only its own volumes go.
  stack down -v --remove-orphans > /dev/null 2>&1
  rm -rf .env.staging infrastructure/private/certs "$work"
  if [ "$code" = 0 ]; then echo "Rehearsal passed."; else echo "Rehearsal FAILED."; fi
  exit "$code"
}
trap finish EXIT
last="the start"
ok() { last="$*"; echo "ok: $*"; }
# Every check stands on a line of its own. Before `&&` a failure would not stop the script.
refuse() { if "$@" > "$work/out" 2>&1; then echo "this should have failed: $*" >&2; exit 1; fi; }
healthy() {
  for part in "$@"; do
    for _ in $(seq 60); do
      state="$(docker inspect -f '{{.State.Health.Status}}' "$(stack ps -q "$part")" 2> /dev/null || true)"
      [ "$state" = healthy ] && break
      sleep 3
    done
    [ "$state" = healthy ] || { echo "$part is not healthy" >&2; exit 1; }
  done
}

umask 077
pg="$(openssl rand -hex 24)"
broker="$(openssl rand -hex 24)"
bash infrastructure/private/certificates.sh "$host" 2
sed -e "s/YOUR_PROJECT/stitchai-rehearsal/" -e "s/YOUR_PRIVATE_HOST/$host/" \
  -e "s/^STITCHAI_SERVICE_KEY=.*/STITCHAI_SERVICE_KEY=sb_secret_$(openssl rand -hex 20)/" \
  -e "s/:POSTGRES_PASSWORD@/:$pg@/" -e "s/:REDIS_PASSWORD@/:$broker@/" \
  -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$pg/" -e "s/^REDIS_PASSWORD=.*/REDIS_PASSWORD=$broker/" \
  -e "s/^STITCHAI_QUEUE=.*/STITCHAI_QUEUE=rehearsal/" -e "s/^PRIVATE_HOST=.*/PRIVATE_HOST=$host/" \
  -e "s|^ALLOWED_RANGES=.*|ALLOWED_RANGES=172.16.0.0/12 192.168.0.0/16 10.0.0.0/8 127.0.0.0/8|" \
  -e "s|^NEXT_PUBLIC_SUPABASE_URL=.*|NEXT_PUBLIC_SUPABASE_URL=https://stitchai-rehearsal.supabase.co|" \
  -e "s/^NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=.*/NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_rehearsal000000000000/" \
  infrastructure/staging.env.example > .env.staging
stack config --quiet
ok "both files fit together"
stack build --quiet
ok "images built"
stack up -d
healthy postgres redis dispatcher worker api web
ok "every service is healthy"

[[ "$(stack run --rm migrate alembic current 2> /dev/null)" == *"(head)"* ]]
ok "database is at the newest revision"
for part in worker:2147483648 api:805306368 dispatcher:268435456 postgres:1073741824; do
  id="$(stack ps -q "${part%%:*}")"
  [ "$(docker inspect -f '{{.HostConfig.Memory}}' "$id")" = "${part##*:}" ]
done
ok "memory limits are set"
stack exec -T worker python -c "
from stitchai_api.capacity import memory_mib, workers
from stitchai_api.config import Settings
assert memory_mib() == 2048 - 256, memory_mib()
assert workers(Settings(concurrency=4)) <= 2"
ok "the worker reads its limit"
[ "$(stack exec -T worker id -u)" = 10001 ]
ok "jobs do not run as root"
stack exec -T worker sh -c 'touch /data/private/readings.try && rm /data/private/readings.try'
ok "kept readings can be written"
refuse stack exec -T worker sh -c 'touch /srv/x'
ok "the program files are read-only"

# Neither service talks without TLS.
stack exec -T postgres sh -c "PGPASSWORD=$pg psql 'host=postgres user=stitch dbname=stitch sslmode=require' -c 'select 1'" > /dev/null
refuse stack exec -T postgres sh -c "PGPASSWORD=$pg psql 'host=postgres user=stitch dbname=stitch sslmode=disable' -c 'select 1'"
answer="$(stack exec -T redis timeout 5 redis-cli -h redis ping 2>&1 || true)"
[[ "$answer" != *PONG* ]]
ok "PostgreSQL and Redis refuse plain connections"

visit() { curl -sS --max-time 20 --cacert infrastructure/private/certs/ca.crt --resolve "$host:443:127.0.0.1" -o "$work/page" -w '%{http_code}' "$@"; }
[ "$(visit "https://$host/")" = 200 ]
ok "the start page comes over HTTPS"
found=""
for path in $(stack exec -T api python -c "
from stitchai_api.main import create_app
for path, ways in create_app().openapi()['paths'].items():
    if 'get' in ways and path.startswith('/api/') and '{' not in path: print(path)" | tr -d '\r'); do
  code="$(stack exec -T api python -c "
import sys, urllib.error, urllib.request
try: print(urllib.request.urlopen('http://127.0.0.1:8000' + sys.argv[1]).status)
except urllib.error.HTTPError as e: print(e.code)" "$path" | tr -d '\r')"
  [ "$code" = 401 ] || { echo "$path answers $code without signing in" >&2; exit 1; }
  found=1
done
[ -n "$found" ]
ok "without signing in nothing is answered"
for part in postgres redis api worker dispatcher; do
  [ -z "$(docker port "$(stack ps -q "$part")")" ] || { echo "$part has a port on the host" >&2; exit 1; }
done
ok "database, Redis and API have no port on the host"

stack exec -T postgres pg_dump -U stitch -Fc --no-owner stitch > "$work/dump"
stack exec -T postgres createdb -U stitch restored
stack exec -T postgres pg_restore -U stitch --no-owner --exit-on-error -d restored < "$work/dump"
same='select count(*) from information_schema.columns where table_schema = current_schema()'
[ "$(stack exec -T postgres psql -U stitch -At -c "$same" stitch)" = "$(stack exec -T postgres psql -U stitch -At -c "$same" restored)" ]
ok "a dump was restored beside the database"

stack kill worker > /dev/null 2>&1
stack up -d worker
healthy worker
ok "a killed worker comes back"
stack stop redis > /dev/null 2>&1
refuse stack exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=20)"
ok "without Redis the service says that it is not ready"
stack start redis > /dev/null 2>&1
for _ in $(seq 40); do
  if stack exec -T api python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/ready', timeout=5)" > /dev/null 2>&1; then
    ok "it recovers by itself"
    exit 0
  fi
  sleep 3
done
echo "the service did not recover" >&2
exit 1
