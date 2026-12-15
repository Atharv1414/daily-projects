#!/usr/bin/env bash
# Factory traffic on a throwaway cluster:
#   1. how fast a 60-day backlog clears with 1, 2, 4 and 8 workers;
#   2. over a year of data, tracing with a recursive query against the closure table, and what the closure costs;
#   3. a mock recall, start to finish.
# Usage: PG_BIN=/path/to/pg/bin SEED_DAYS=365 ./scripts/bench.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -n "${PG_BIN:-}" ]; then export PATH="$PG_BIN:$PATH"; fi
if [ "$(uname)" = Darwin ]; then export LC_ALL=en_US.UTF-8; else export LC_ALL=C.UTF-8; fi

work=$(mktemp -d)
port=${PG_TEST_PORT:-54331}
cleanup() { pg_ctl -D "$work/data" -m immediate stop >/dev/null 2>&1 || true; rm -rf "$work"; }
trap cleanup EXIT
initdb -D "$work/data" -U postgres --auth=trust --encoding=UTF8 --locale=C >/dev/null
pg_ctl -D "$work/data" -o "-p $port -k $work -c listen_addresses='' -c max_wal_size=4GB" \
    -l "$work/log" -w start >/dev/null
export PGHOST="$work" PGPORT="$port" PGUSER=postgres
q() { psql -X -q -v ON_ERROR_STOP=1 -t -A "$@"; }
show() { psql -X -q -v ON_ERROR_STOP=1 -P footer=off "$@"; }
now() { python3 -c 'import time; print(time.time())'; }

# $1 = database, $2 = days. Only the inbox is analysed: statistics taken while the lot tables are
# still empty would make the planner choose full scans for them, and the workers would keep those
# plans as the tables grow.
build() {
    createdb -O postgres "$1"
    export PGDATABASE="$1"
    for file in db/migrations/V*.sql db/seed.sql; do q -f "$file" >/dev/null; done
    q -c "select seed_factory($2)"
    q -c "vacuum analyze event_inbox"
    export PGDATABASE=postgres
}

build backlog 60
echo
echo "| Workers | Messages | Seconds | Messages/s | Left over | Integrity errors |"
echo "|---:|---:|---:|---:|---:|---:|"
for workers in 1 2 4 8; do
    PGDATABASE=postgres createdb -T backlog "run$workers"
    export PGDATABASE="run$workers"
    start=$(now)
    pids=()
    for _ in $(seq "$workers"); do q -c "call drain_inbox()" & pids+=("$!"); done
    for pid in "${pids[@]}"; do wait "$pid"; done
    end=$(now)
    q -c "select format('| %s | %s | %s | %s | %s | %s |', $workers, count(*),
            round(($end - $start)::numeric, 2), round(count(*) / ($end - $start)::numeric),
            count(*) filter (where status in ('pending', 'waiting')),
            (select count(*) from integrity_errors) + (select count(*) from closure_errors()))
          from event_inbox"
done
export PGDATABASE=postgres
echo
build year "${SEED_DAYS:-365}"
export PGDATABASE=year
q -c "call drain_inbox(200)"
q -c "vacuum analyze"

# Best of five executions, in ms.
timing() {
    for _ in 1 2 3 4 5; do
        q -c "explain (analyze, timing off, summary on) $1" | sed -En 's/^Execution Time: ([0-9.]+) ms/\1/p'
    done | sort -n | head -1
}
suspect=$(q -c "select l.code from lot as l join product as p using (product_id)
                join lot_closure as c on c.ancestor_id = l.lot_id
                where p.sku = 'ONIONPWD' group by l.code order by count(*) desc, l.code limit 1")
meal=$(q -c "select code from lot join product using (product_id) where sku = 'MEAL-TIKKA'
             order by made_at desc limit 1")
echo
echo "Suspect lot: $suspect. Closure: $(q -c "select count(*) || ' pairs, ' || pg_size_pretty(pg_total_relation_size('lot_closure')) from lot_closure"), edges: $(q -c "select count(*) || ', ' || pg_size_pretty(pg_total_relation_size('lot_edge')) from lot_edge")"
echo
echo "| Question | Recursive query | Closure table |"
echo "|---|---:|---:|"
walk="with recursive w as (select lot_id from lot where code = '$suspect' union
      select e.child_id from w join lot_edge as e on e.parent_id = w.lot_id and e.removed_by is null)
      select count(*) from w"
closure="select count(*) from lot_closure where ancestor_id = (select lot_id from lot where code = '$suspect')"
echo "| Everything made from one lot | $(timing "$walk") ms | $(timing "$closure") ms |"
back="with recursive w as (select lot_id from lot where code = '$meal' union
      select e.parent_id from w join lot_edge as e on e.child_id = w.lot_id and e.removed_by is null)
      select count(*) from w"
closure_back="select count(*) from lot_closure where descendant_id = (select lot_id from lot where code = '$meal')"
echo "| Everything in one meal | $(timing "$back") ms | $(timing "$closure_back") ms |"
all="with recursive w as (select lot_id as root, lot_id from lot join product using (product_id) where kind = 'raw' union
     select w.root, e.child_id from w join lot_edge as e on e.parent_id = w.lot_id and e.removed_by is null)
     select count(*) from w"
closure_all="select count(*) from lot_closure join lot on lot_id = ancestor_id join product using (product_id) where kind = 'raw'"
echo "| Reach of every raw lot | $(timing "$all") ms | $(timing "$closure_all") ms |"
echo "| With weights (trace_forward) | $(timing "select * from trace_forward('$suspect')") ms | n/a |"

# For the recall, take the onion powder with the most affected stock still in the building.
suspect=$(q -c "select a.code from lot as a join product as p using (product_id)
                join lot_closure as c on c.ancestor_id = a.lot_id
                join lot as d on d.lot_id = c.descendant_id and d.on_hand_g > 0
                where p.sku = 'ONIONPWD' group by a.code order by sum(d.on_hand_g) desc limit 1")
echo
echo "== Mock recall: the supplier of $suspect reports peanut"
q -c "insert into lot_extra_allergen (lot_id, allergen, note)
      select lot_id, 'peanut', 'supplier notice' from lot where code = '$suspect'"
show -c "select sku, allergen, count(*) as lots, round(sum(on_hand_g) / 1000) as on_hand_kg
         from undeclared_allergen group by sku, allergen order by lots desc"
start=$(now)
case=$(q -c "select open_recall(array['$suspect'], 'Peanut in onion powder', 'Supplier notice', 'q.manager')")
echo "recall opened and every lot held in $(q -c "select round((($(now) - $start) * 1000)::numeric)") ms"
echo
show -c "select lots, finished_lots, held_kg, despatched_kg, customers, finished_accounted_pct
         from recall_summary where case_id = $case"
last=$(q -c "select max(made_at)::date from lot as l join recall_lot as rl using (lot_id)")
echo "call list as of $last, the day the last affected lot was made"
show -c "select call_order, customer, orders, lots, sent_kg, still_in_date_kg
         from recall_call_list($case, '$last')"
echo "== Where that meal came from: $meal"
show -c "select depth, code, share, supplier, supplier_lot from trace_back('$meal') order by depth, share desc"
echo "== How big would a recall be, by ingredient?"
show -c "select coalesce(sku, 'ALL') as ingredient, lots, median_finished_lots, worst_finished_lots,
         median_kg, worst_kg, most_products from recall_size order by is_total, worst_kg desc limit 8"
echo "== Feed quality"
show -c "select feed, messages, applied, cancelled, quarantined, arrived_early, resends_ignored, applied_pct
         from feed_quality order by is_total, messages desc"
show -c "select 'already counted' as late_scans_absorbed_by_a_count, count(*) from stock_move where reason = 'already counted'"
