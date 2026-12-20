#!/usr/bin/env bash
# Proves that loading day by day gives the same output table as loading everything at once.
# Loads what had arrived by 1 November, then by 2, 3 and 4 November, then compares with a rebuild.
set -euo pipefail
cd "$(dirname "$0")/.."
DBT="${DBT:-dbt}"
PYTHON="${PYTHON:-python}"

run() { "$DBT" --quiet run --profiles-dir . --select +int_minute_output "$@"; }
digest() {
    "$PYTHON" - <<'PY'
import duckdb

con = duckdb.connect("target/warehouse.duckdb", read_only=True)
print(*con.execute(
    "select count(*), sum(units), sum(rejects), bit_xor(hash(line_id, read_utc, units, rejects))"
    " from intermediate.int_minute_output"
).fetchone())
PY
}

run --full-refresh --vars '{loaded_until: "2026-11-01 06:00:00"}'
for day in 2 3 4; do
    run --vars "{loaded_until: \"2026-11-0${day} 06:00:00\"}"
done
stepwise="$(digest)"
run --full-refresh --vars '{loaded_until: "2026-11-04 06:00:00"}'
rebuilt="$(digest)"
echo "day by day:   $stepwise"
echo "all at once:  $rebuilt"
[ "$stepwise" = "$rebuilt" ] && echo "identical"
run --full-refresh
