#!/usr/bin/env bash
# Benchmarks on a throwaway cluster with a larger seed:
#   1. EXPLAIN ANALYZE timings for three hot queries, without and then with their index;
#   2. four concurrent workers draining the direct debit queue through SKIP LOCKED.
# Usage: PG_BIN=/path/to/pg/bin SEED_SUPPORTERS=20000 ./scripts/bench.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -n "${PG_BIN:-}" ]; then export PATH="$PG_BIN:$PATH"; fi
if [ "$(uname)" = Darwin ]; then export LC_ALL=en_US.UTF-8; else export LC_ALL=C.UTF-8; fi

work=$(mktemp -d)
port=${PG_TEST_PORT:-54331}
cleanup() { pg_ctl -D "$work/data" -m immediate stop >/dev/null 2>&1 || true; rm -rf "$work"; }
trap cleanup EXIT

initdb -D "$work/data" -U postgres --auth=trust --encoding=UTF8 --locale=C >/dev/null
pg_ctl -D "$work/data" -o "-p $port -k $work -c listen_addresses='' -c max_connections=20" -l "$work/log" -w start >/dev/null
export PGHOST="$work" PGPORT="$port" PGUSER=postgres PGDATABASE=app
createdb app
q() { psql -X -q -v ON_ERROR_STOP=1 -t -A "$@"; }

for migration in db/migrations/V*.sql; do q -f "$migration" >/dev/null; done
start=$(date +%s)
echo "seed: $(q -f db/seed.sql -c "select seed_demo_data(${SEED_SUPPORTERS:-20000})" | tail -1) in $(( $(date +%s) - start )) s"

# A year of daily scheduling gives the queue a realistic history of finished jobs.
q -c "select sum(schedule_collections(d::date)) from generate_series(date '2024-11-01', date '2025-10-31', interval '1 day') as d" >/dev/null
q -c "update collection_job set state = 'succeeded'" >/dev/null
q -c "select schedule_collections('2025-11-15')" >/dev/null
q -c "vacuum analyze" >/dev/null
echo "jobs: $(q -c "select count(*) || ' total, ' || count(*) filter (where state = 'queued') || ' queued' from collection_job")"

timing() {  # best of five runs of planning + execution time, in ms
    local best=""
    for _ in 1 2 3 4 5; do
        t=$(q -c "explain (analyze, timing off, summary on) $1" \
            | sed -En 's/^(Planning|Execution) Time: ([0-9.]+) ms/\2/p' | awk '{s += $1} END {printf "%.3f", s}')
        best=$(echo "$t ${best:-$t}" | awk '{print ($1 < $2) ? $1 : $2}')
    done
    echo "$best"
}

compare() {  # label, index to drop and recreate, query
    local without with ddl
    ddl=$(q -c "select pg_get_indexdef('$2'::regclass)")
    q -c "drop index $2" >/dev/null
    without=$(timing "$3")
    q -c "$ddl" >/dev/null
    q -c "analyze" >/dev/null
    with=$(timing "$3")
    printf '%-44s %10s ms %10s ms %8sx\n' "$1" "$without" "$with" "$(echo "$without $with" | awk '{printf "%.0f", $1 / $2}')"
}

echo
printf '%-44s %13s %13s %9s\n' "query (plan + execute)" "no index" "with index" "speed-up"
compare "worker claim: next 50 queued jobs" collection_job_ready_idx \
    "select job_id from collection_job where state = 'queued' and run_after <= now() order by run_after, job_id limit 50"
compare "supporter search: websearch 'okoro ls1'" supporter_search_idx \
    "select supporter_id from supporter where search @@ websearch_to_tsquery('simple', 'okoro ls1')"
sid=$(q -c "select supporter_id from donation where charity_id = 2 and supporter_id is not null group by 1 order by count(*) desc limit 1")
compare "one supporter's history, all 84 months" donation_supporter_idx \
    "select received_on, amount_pence from donation where charity_id = 2 and supporter_id = $sid order by received_on"
compare "one supporter's history, last 12 months" donation_supporter_idx \
    "select received_on, amount_pence from donation where charity_id = 2 and supporter_id = $sid and received_on >= '2024-12-01' order by received_on"

echo
echo "partition pruning, April 2025 total:"
q -c "explain (analyze, timing off, costs off) select sum(amount_pence) from donation where received_on between '2025-04-01' and '2025-04-30'" \
    | grep -E "Seq Scan|Index|Execution Time" | sed 's/^/  /'

echo
queued=$(q -c "select count(*) from collection_job where state = 'queued'")
echo "concurrency: 4 workers draining $queued queued jobs, 25 at a time"
start=$(date +%s)
for w in 1 2 3 4; do
    ( while [ "$(q -c "select count(*) from claim_collection_jobs('worker-$w', 25)")" -gt 0 ]; do :; done ) &
done
wait
echo "  drained in $(( $(date +%s) - start )) s"
q -c "select '  ' || locked_by || ': ' || count(*) from collection_job where state = 'running' group by locked_by order by locked_by"
echo "  $(q -c "select 'claimed ' || count(*) || ', claimed twice ' || count(*) filter (where attempts > 1) || ', left queued ' || (select count(*) from collection_job where state = 'queued') from collection_job where state = 'running'")"
