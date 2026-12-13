#!/usr/bin/env sh
set -eu
exec python3.12 "$(dirname "$0")/local.py" "$@"
