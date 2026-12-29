#!/bin/sh
# Runs once, when the database is made. Connections over the network need TLS.
set -eu
sed -i 's/^host\([[:space:]]\+all[[:space:]]\+all[[:space:]]\+all[[:space:]]\)/hostssl\1/' "$PGDATA/pg_hba.conf"
grep -q '^hostssl' "$PGDATA/pg_hba.conf"
