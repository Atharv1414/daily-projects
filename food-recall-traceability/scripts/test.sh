#!/usr/bin/env bash
# Spins up a throwaway PostgreSQL cluster, applies migrations in order, loads db/seed.sql with
# SEED_DAYS days of synthetic factory events, then runs every tests/test_*.sql file in its own
# transaction (rolled back) after the helpers and the fixture, failing on the first error.
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -n "${PG_BIN:-}" ]; then export PATH="$PG_BIN:$PATH"; fi
# The postmaster refuses to start on macOS without a valid LC_ALL.
if [ "$(uname)" = Darwin ]; then export LC_ALL=en_US.UTF-8; else export LC_ALL=C.UTF-8; fi
for tool in initdb pg_ctl psql createdb; do
    command -v "$tool" >/dev/null || { echo "missing $tool (set PG_BIN)"; exit 1; }
done

work=$(mktemp -d)
port=${PG_TEST_PORT:-54329}
cleanup() { pg_ctl -D "$work/data" -m immediate stop >/dev/null 2>&1 || true; rm -rf "$work"; }
trap cleanup EXIT

initdb -D "$work/data" -U postgres --auth=trust --encoding=UTF8 --locale=C >/dev/null
pg_ctl -D "$work/data" -o "-p $port -k $work -c listen_addresses=''" -l "$work/log" -w start >/dev/null
export PGHOST="$work" PGPORT="$port" PGUSER=postgres PGDATABASE=app
createdb app

psql_run() { psql -X -q -v ON_ERROR_STOP=1 "$@"; }

for migration in db/migrations/V*.sql; do
    echo "migrate $(basename "$migration")"
    psql_run -f "$migration"
done

psql_run -f db/seed.sql
echo "seed: $(psql_run -t -A -c "select seed_factory(${SEED_DAYS:-21})")"

# The whole backlog is worked by several sessions at once, which is what production looks like and
# what a single rolled-back test transaction cannot show.
workers=()
for _ in 1 2 3 4; do
    psql_run -c "call drain_inbox()" &
    workers+=("$!")
done
for worker in "${workers[@]}"; do wait "$worker"; done
psql_run -c "call drain_inbox()"
echo "drained by 4 workers: $(psql_run -t -A -c "
    select string_agg(status || ' ' || n, ', ' order by status)
    from (select status::text, count(*) as n from event_inbox group by status) as s")"

passed=0
failed=0
for test_file in tests/test_*.sql; do
    echo "== $(basename "$test_file")"
    if output=$( { echo 'begin;'; cat tests/00_helpers.sql tests/01_fixture.sql "$test_file"; echo 'rollback;'; } \
            | psql_run 2>&1 ); then
        echo "$output" | grep -E '^(psql:.*)?NOTICE: +ok - ' | sed -E 's/.*NOTICE: +/  /'
        passed=$((passed + $(echo "$output" | grep -cE 'NOTICE: +ok - ' || true)))
    else
        echo "$output" | grep -E 'NOTICE: +ok - |ERROR' | sed -E 's/^psql:[^:]*:[0-9]+: //'
        failed=$((failed + 1))
    fi
done

echo "assertions passed: $passed, failing test files: $failed"
[ "$failed" -eq 0 ]
