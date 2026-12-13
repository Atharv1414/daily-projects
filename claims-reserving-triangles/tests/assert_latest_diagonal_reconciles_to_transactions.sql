-- The paid and incurred on the current diagonal must equal the deduplicated transactions dated
-- on or before the valuation date, to the penny, for every line.
with diagonal as (
    select
        line_code,
        sum(paid_pence) as paid_pence,
        sum(incurred_pence) as incurred_pence
    from {{ ref('int_triangle_cells') }}
    where valuation = 'current' and is_latest_diagonal
    group by line_code
),

ledger as (
    select
        line_code,
        sum(paid_pence) as paid_pence,
        sum(paid_pence + case_movement_pence) as incurred_pence
    from {{ ref('stg_claim_transactions') }}
    where txn_date <= cast('{{ var("valuation_date") }}' as date)
    group by line_code
)

select
    coalesce(d.line_code, l.line_code) as line_code,
    d.paid_pence as triangle_paid,
    l.paid_pence as ledger_paid,
    d.incurred_pence as triangle_incurred,
    l.incurred_pence as ledger_incurred
from diagonal as d
full outer join ledger as l on d.line_code = l.line_code
where
    d.paid_pence is distinct from l.paid_pence
    or d.incurred_pence is distinct from l.incurred_pence
