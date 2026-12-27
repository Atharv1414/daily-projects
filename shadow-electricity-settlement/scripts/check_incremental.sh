#!/usr/bin/env bash
# Runs the project as if on four different days, adding only new runs each time, and compares the
# result with a build from nothing. They must be the same, row for row.
set -euo pipefail
cd "$(dirname "$0")/.."

fingerprint() {
    python - <<'PY'
import duckdb

query = """
    select count(*), count(file_id), sum(hash(settlement_date, run_code, meter_id, file_id)::hugeint)
    from intermediate.int_shadow_inputs
"""
print(*duckdb.connect("target/warehouse.duckdb", read_only=True).execute(query).fetchone())
PY
}

upstream="+int_shadow_inputs"
dbt run --quiet --profiles-dir . --full-refresh --select "$upstream" --vars '{as_at: "2025-10-20"}'
for day in 2026-01-31 2026-06-30 2026-12-24; do
    dbt run --quiet --profiles-dir . --select "$upstream" --vars "{as_at: \"$day\"}"
done
in_steps=$(fingerprint)
dbt run --quiet --profiles-dir . --full-refresh --select "$upstream"
at_once=$(fingerprint)

echo "in four steps: $in_steps"
echo "all at once:   $at_once"
[ "$in_steps" = "$at_once" ] && echo identical
