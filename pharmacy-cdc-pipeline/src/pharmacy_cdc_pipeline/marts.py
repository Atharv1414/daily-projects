"""Gold layer: business views over the replicated silver and history tables."""

from __future__ import annotations

from .warehouse import Warehouse

VIEWS = {
    # Items dispensed per pharmacy per day (a prescription counts when it is dispensed).
    "mart_daily_dispensing": """
        SELECT
            ph.name AS pharmacy,
            CAST(CAST(rx.dispensed_at AS TIMESTAMP) AS DATE) AS day,
            count(DISTINCT rx.rx_id) AS prescriptions,
            count(it.item_id) AS items
        FROM silver_prescription AS rx
        JOIN silver_pharmacy AS ph ON ph.pharmacy_id = rx.pharmacy_id
        JOIN silver_rx_item AS it ON it.rx_id = rx.rx_id AND NOT it._deleted
        WHERE NOT rx._deleted AND rx.dispensed_at IS NOT NULL
        GROUP BY ALL
    """,
    # Hours from a prescription arriving to it being dispensed.
    "mart_turnaround": """
        SELECT
            ph.name AS pharmacy,
            count(*) AS dispensed,
            round(quantile_cont(date_diff('minute', CAST(rx.received_at AS TIMESTAMP),
                CAST(rx.dispensed_at AS TIMESTAMP)) / 60.0, 0.5), 1) AS median_hours,
            round(quantile_cont(date_diff('minute', CAST(rx.received_at AS TIMESTAMP),
                CAST(rx.dispensed_at AS TIMESTAMP)) / 60.0, 0.9), 1) AS p90_hours
        FROM silver_prescription AS rx
        JOIN silver_pharmacy AS ph ON ph.pharmacy_id = rx.pharmacy_id
        WHERE NOT rx._deleted AND rx.dispensed_at IS NOT NULL
        GROUP BY ALL
    """,
    # Owings: items the pharmacy could not supply in full when the prescription arrived.
    "mart_owings": """
        SELECT
            drug_code,
            count(*) AS items,
            count(*) FILTER (WHERE owing > 0) AS owed_items,
            round(100.0 * count(*) FILTER (WHERE owing > 0) / count(*), 1) AS owing_pct,
            sum(owing) AS units_owed
        FROM silver_rx_item
        WHERE NOT _deleted
        GROUP BY drug_code
    """,
    # Time prescriptions spend in each status, from SCD2 history.
    "mart_status_durations": """
        SELECT
            status,
            count(*) AS periods,
            round(quantile_cont(date_diff('minute', valid_from, valid_to) / 60.0, 0.5), 1)
                AS median_hours
        FROM hist_prescription
        WHERE valid_to IS NOT NULL AND _op <> 'R' AND status IN ('received', 'dispensed')
        GROUP BY status
    """,
    # How many times patients moved house, from history: an SCD2-only question.
    "mart_patient_moves": """
        SELECT moves, count(*) AS patients
        FROM (
            SELECT patient_id, count(DISTINCT postcode) - 1 AS moves
            FROM hist_patient
            WHERE postcode IS NOT NULL
            GROUP BY patient_id
        )
        GROUP BY moves
    """,
}


def build(warehouse: Warehouse) -> list[str]:
    for name, sql in VIEWS.items():
        warehouse.con.execute(f"CREATE OR REPLACE VIEW {name} AS {sql}")
    return list(VIEWS)
