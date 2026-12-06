#!/usr/bin/env bash
# Benchmarks and a demo on a throwaway cluster with a larger seed:
#   1. EXPLAIN ANALYZE timings for three hot queries, without and then with their index;
#   2. two sessions accepting offers for the last opening at the same moment;
#   3. the main reports, as a recruiter or manager would see them.
# Usage: PG_BIN=/path/to/pg/bin SEED_CANDIDATES=20000 ./scripts/bench.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -n "${PG_BIN:-}" ]; then export PATH="$PG_BIN:$PATH"; fi
if [ "$(uname)" = Darwin ]; then export LC_ALL=en_US.UTF-8; else export LC_ALL=C.UTF-8; fi

work=$(mktemp -d)
port=${PG_TEST_PORT:-54331}
cleanup() { pg_ctl -D "$work/data" -m immediate stop >/dev/null 2>&1 || true; rm -rf "$work"; }
trap cleanup EXIT

initdb -D "$work/data" -U postgres --auth=trust --encoding=UTF8 --locale=C >/dev/null
pg_ctl -D "$work/data" -o "-p $port -k $work -c listen_addresses=''" -l "$work/log" -w start >/dev/null
export PGHOST="$work" PGPORT="$port" PGUSER=postgres PGDATABASE=app
createdb app
q() { psql -X -q -v ON_ERROR_STOP=1 -t -A "$@"; }
show() { psql -X -q -v ON_ERROR_STOP=1 -P footer=off "$@"; }

for migration in db/migrations/V*.sql; do q -f "$migration" >/dev/null; done
start=$(date +%s)
echo "seed: $(q -f db/seed.sql -c "select seed_demo_data(${SEED_CANDIDATES:-20000})" | tail -1) in $(( $(date +%s) - start )) s"
q -c "vacuum analyze" >/dev/null

# Best of five runs of planning + execution time, in ms. $2 (optional) runs first in the same
# transaction, e.g. "drop index x", and is rolled back.
timing() {
    local best="" t
    for _ in 1 2 3 4 5; do
        t=$(q -c "begin;" -c "${2:-select 1}" -c "explain (analyze, timing off, summary on) $1" -c "rollback;" \
            | sed -En 's/^(Planning|Execution) Time: ([0-9.]+) ms/\2/p' | awk '{s += $1} END {printf "%.3f", s}')
        best=$(echo "$t ${best:-$t}" | awk '{print ($1 < $2) ? $1 : $2}')
    done
    echo "$best"
}

plan() {
    q -c "begin;" -c "${2:-select 1}" -c "explain $1" -c "rollback;" \
        | grep -oE '(Bitmap Index Scan on|Index Scan using|Index Only Scan using|Seq Scan on) [a-z_]+' | head -1
}

compare() {  # name, index to drop, query
    printf '| %s | %s ms (%s) | %s ms (%s) |\n' "$1" \
        "$(timing "$3" "drop index $2")" "$(plan "$3" "drop index $2")" "$(timing "$3")" "$(plan "$3")"
}

echo
echo "| Query | Without index | With index |"
echo "|---|---|---|"
compare "Full-text CV search" candidate_search_idx \
    "select candidate_id from candidate where search_doc @@ websearch_to_tsquery('english', 'ifrs credit risk') and anonymised_at is null"
compare "Fuzzy name lookup (trigram)" candidate_name_trgm_idx \
    "select candidate_id from candidate where full_name % 'Priya Pattel'"
compare "Pipeline for one requisition" application_requisition_stage_idx \
    "select stage, count(*) from application where requisition_id = 42 group by stage"

echo
echo "== Two sessions accept offers for the last opening at the same moment"
setup=$(q -c "
    insert into requisition (client_id, hiring_manager_id, owner_id, title, salary_min, salary_max, status)
    select r.client_id, r.hiring_manager_id, r.owner_id, 'Race test', 40000, 50000, 'open'
    from requisition as r order by r.requisition_id limit 1
    returning requisition_id;" | head -1)
offers=$(q -c "
    with c as (
        select candidate_id from candidate
        where right_to_work and merged_into is null and anonymised_at is null
        order by candidate_id limit 2
    ), a as (
        select submit_application(candidate_id, $setup, 'job_board') as app from c
    )
    select app from a;" | tr '\n' ' ')
for app in $offers; do
    q -c "select move_application($app, 'screening'); select move_application($app, 'shortlisted');
          select move_application($app, 'interview');" >/dev/null
done
read -r app1 app2 <<<"$offers"
o1=$(q -c "select extend_offer($app1, 45000, current_date + 30)" | tail -1)
o2=$(q -c "select extend_offer($app2, 46000, current_date + 30)" | tail -1)
( q -c "begin;" -c "select 'session A placed: ' || accept_offer($o1);" -c "select pg_sleep(1);" -c "commit;" \
    2>&1 | grep -v '^$' | sed 's/^/  /' ) &
sleep 0.3
q -c "select 'session B placed: ' || accept_offer($o2);" 2>&1 | grep -v CONTEXT | sed -E 's/^(psql:[^:]*:[0-9]+: )?/  session B: /' || true
wait
show -c "select status, filled, openings from requisition where requisition_id = $setup"

echo "== Funnel by source (all clients)"
show -c "select source, applied, shortlisted, interviewed, offered, hired, applied_to_hire_pct, offer_acceptance_pct
         from funnel where grouping_level = 2 order by applied desc"
echo "== Funnel totals"
show -c "select applied, screened, shortlisted, interviewed, offered, hired, applied_to_hire_pct, offer_acceptance_pct
         from funnel where grouping_level = 3"
echo "== Median working days in each stage"
show -c "select stage, periods, median_working_days, p90_working_days from stage_durations order by stage"
echo "== Time to hire by client"
show -c "select * from time_to_hire order by client"
echo "== Equal-opportunities shortlisting check (gender)"
show -c "select client, gender, applicants, shortlist_rate_pct, adverse_impact_ratio, p_value, adverse_impact_flag
         from eo_shortlisting where gender in ('woman', 'man') order by client, gender"
echo "== Top matches for requisition 1"
show -c "select r.title, r.salary_min, r.salary_max from requisition as r where requisition_id = 1"
show -c "select candidate_id, score, skills_met || '/' || skills_required as skills, salary_fit, notice_fit, location_match
         from match_candidates(1, 5)"
echo "== Likely duplicate records"
show -c "select reason, count(*) from find_duplicate_candidates() group by reason order by reason"
