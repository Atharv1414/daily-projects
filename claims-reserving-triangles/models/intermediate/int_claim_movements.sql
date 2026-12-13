-- Paid and case movements per line, accident quarter and transaction quarter, plus the number of
-- claims first reported in each quarter. This is the only aggregate the triangles read.
with money as (
    select
        line_code,
        accident_q,
        txn_q as calendar_q,
        sum(paid_pence) as paid_pence,
        sum(case_movement_pence) as case_movement_pence,
        0 as reported_claims
    from {{ ref('stg_claim_transactions') }}
    group by line_code, accident_q, txn_q
),

reports as (
    select
        line_code,
        accident_q,
        report_q as calendar_q,
        0 as paid_pence,
        0 as case_movement_pence,
        count(*) as reported_claims
    from {{ ref('stg_claims') }}
    group by line_code, accident_q, report_q
),

combined as (
    select * from money
    union all
    select * from reports
)

select
    line_code,
    accident_q,
    calendar_q,
    sum(paid_pence) as paid_pence,
    sum(case_movement_pence) as case_movement_pence,
    sum(reported_claims) as reported_claims
from combined
group by line_code, accident_q, calendar_q
