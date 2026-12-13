-- One row per financial transaction. Re-sent rows (same txn_id) are dropped, keeping the first
-- load. Each row is split into its effect on paid and on the outstanding case reserve, so that
-- incurred = paid + case can be accumulated without caring about transaction types downstream.
with deduplicated as (
    select *
    from {{ ref('raw_claim_transactions') }}
    qualify row_number() over (partition by txn_id order by loaded_at) = 1
)

select
    t.txn_id,
    t.claim_id,
    c.line_code,
    c.accident_q,
    t.txn_date,
    {{ quarter_index('t.txn_date') }} as txn_q,
    t.txn_type,
    t.reverses_txn_id,
    case
        when t.txn_type in ('payment', 'payment_reversal', 'recovery') then t.amount_pence
        else 0
    end as paid_pence,
    case
        when t.txn_type in ('reserve_open', 'reserve_change') then t.amount_pence
        else 0
    end as case_movement_pence
from deduplicated as t
inner join {{ ref('stg_claims') }} as c on t.claim_id = c.claim_id
