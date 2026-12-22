#!/usr/bin/env bash
# Builds a full-sized library on a throwaway cluster and measures:
#   1. how the deals turned out and how long each one took;
#   2. "what can I sell?" from the availability grid, with and without its GiST indexes, against
#      working it out from contracts each time;
#   3. a few of the reports, with real output.
# Takes about half a minute. Usage: PG_BIN=/path/to/pg/bin ./scripts/bench.sh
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
q() { psql -X -q -t -A -v ON_ERROR_STOP=1 "$@"; }
show() { psql -X -q -v ON_ERROR_STOP=1 -P footer=off -c "$1"; echo; }

for file in db/migrations/V*.sql db/seed.sql; do q -f "$file"; done
q -c "select seed_library(${WORKS:-250})" >/dev/null
q -c "vacuum analyze"
deals=${DEALS:-4000}
start=$(python3 -c 'import time; print(time.time())')
# In batches, as deals come in over years: one giant transaction would drag its dead rows along.
outcomes=$(mktemp)
for from in $(seq 1 400 "$deals"); do
    q -c "select * from seed_deals($from, $((from + 399)), '2026-12-22')" >> "$outcomes"
    q -c "vacuum analyze"
done
awk -F'|' '{ n[$1] += $2 } END { for (o in n) print n[o], o }' "$outcomes" | sort -rn
rm -f "$outcomes"
python3 -c "import time; s = time.time() - $start; print(f'{$deals} attempts in {s:.1f} s, {1000 * s / $deals:.1f} ms each')"
q -c "select seed_activity('2026-12-22')" >/dev/null
q -c "vacuum analyze"
show "select (select count(*) from work where kind <> 'series') as films_and_seasons,
             (select count(*) from claim) as claims, (select count(*) from rights_cell) as grid_cells,
             pg_size_pretty(pg_relation_size('rights_cell')) as grid_size,
             pg_size_pretty(pg_relation_size('rights_cell_shared_idx')
                            + pg_relation_size('rights_cell_exclusive_idx')) as gist_size,
             (select count(*) from transmission) as showings,
             (select count(*) from integrity_error) as integrity_errors"

# Median of seven runs, in ms.
timing() {
    for _ in 1 2 3 4 5 6 7; do
        q -c "explain (analyze, timing off, summary on) $1" \
            | sed -En 's/^Execution Time: ([0-9.]+) ms/\1/p'
    done | sort -n | sed -n 4p
}
grid() { echo "select * from find_available('$1', '$2', '$3', true)"; }
from_contracts() {
    echo "with grid as (select * from computed_cells(array(select work_id from work)))
          select work_id from grid
          where country_id in (select countries_in(territory_id_of('$1'), '{}'))
            and media_id in (select media_id from media_leaf where ancestor_id = media_id_of('$2'))
            and exclusive_free @> daterange '$3' group by work_id"
}
ask() { "$1" "$2" "$3" "$4"; }
window='[2027-01-01,2029-01-01)'
rows=""
for place in "GB SVOD" "NORDICS FREETV" "EUROPE SUBSCRIPTION" "WORLD ALLMEDIA"; do
    set -- $place
    rows="$rows$1 $2 $(q -c "select count(*) from ($(grid "$1" "$2" "$window")) as x") \
$(timing "$(ask from_contracts "$1" "$2" "$window")") $(timing "$(ask grid "$1" "$2" "$window")")
"
done
q -c "drop index rights_cell_shared_idx, rights_cell_exclusive_idx"
echo "| Exclusive, 2027-2028 | Titles free | From contracts | Grid, no GiST | Grid with GiST |"
echo "|---|---:|---:|---:|---:|"
echo "$rows" | while read -r place media found contracts gist; do
    [ -n "$place" ] || continue
    echo "| $place, $media | $found | $contracts ms | $(timing "$(ask grid "$place" "$media" "$window")") ms | $gist ms |"
done
echo

busy=$(q -c "select work_id from claim where media_id = media_id_of('SVOD') and kind = 'exclusive'
             and country_id = territory_id_of('SE') and period && daterange('2027-01-01', '2028-01-01')
             group by work_id order by work_id limit 1")
show "select title from work where work_id = $busy"
show "select * from availability_of($busy, 'EUROPE', 'SVOD', true, '2027-01-01')"
show "select next_window($busy, 'NORDICS', 'SVOD', 365, true, '2027-01-01') as first_free_year"
draft=$(q -c "select create_deal(1, 'EUROPE', jsonb_build_array(jsonb_build_object('work', $busy,
          'territory', 'EUROPE', 'media', 'SUBSCRIPTION', 'from', '2027-01-01', 'to', '2030-01-01',
          'exclusive', true)))")
show "select reason, media_code, countries, days, other_deal_id from explain_conflicts($draft)"
show "select l.licensee_name, w.title, t.code as country, u.max_runs, u.runs_used
      from run_usage as u join deal as d using (deal_id) join licensee as l using (licensee_id)
      join work as w using (work_id)
      join territory as t on t.territory_id = u.country_id
      where u.runs_over > 0 order by u.runs_over desc, u.line_id, t.code limit 5"
show "select count(*) as counts_kept, count(*) filter (where runs_over > 0) as over_limit,
             (select count(*) from transmission where line_id is null) as unlicensed_showings
      from run_usage"
show "select quarter, round(received_pence / 100.0, 2) as received, round(producer_to_date / 100.0, 2) as producer_share,
             round(recouped_to_date / 100.0, 2) as recouped, round(payable_pence / 100.0, 2) as payable
      from producer_statement where acquisition_id = (
          select acquisition_id from producer_statement group by acquisition_id
          having count(*) between 4 and 7 and count(*) filter (where payable_pence = 0) >= 2
             and max(payable_pence) > 0 order by acquisition_id limit 1) order by quarter"
