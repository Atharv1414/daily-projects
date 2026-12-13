-- Simulated financial transactions per claim: a case reserve opened at notification, then
-- payments spread over the settlement period with the case reserve moved at each payment, and
-- salvage or third-party recoveries on some motor claims. Payments are inflated from the
-- accident month to the payment month by gen_claims_index.
-- The case estimate starts at severity x case_factor (bodily injury is under-reserved at first)
-- and moves linearly to the true cost by the final payment, so incurred develops too.
-- Messiness: about 1.5% of rows are re-sent with the same txn_id, and about 0.6% of payments are
-- reversed and re-issued a week later.
with claims as (
    select *
    from {{ ref('raw_claims') }}
    qualify row_number() over (partition by claim_id order by extracted_at) = 1
),

indexed as (
    select
        c.*,
        a.claims_index as accident_index
    from claims as c
    inner join {{ ref('gen_claims_index') }} as a
        on date_trunc('month', c.accident_date) = a.month_start
),

payments as (
    select
        c.claim_id,
        k.range as payment_no,
        c.payment_count,
        c.report_date
        + cast(round(c.settle_days * k.range / c.payment_count) as integer) as txn_date,
        c.severity_pence_2021 * c.case_factor as initial_case_2021,
        c.severity_pence_2021 / c.payment_count as share_2021,
        c.accident_index,
        c.has_recovery,
        c.severity_pence_2021
    from indexed as c
    inner join range(1, 7) as k on c.payment_count >= k.range
),

payments_nominal as (
    select
        p.*,
        round(p.share_2021 * i.claims_index / p.accident_index) as payment_pence
    from payments as p
    inner join {{ ref('gen_claims_index') }} as i
        on date_trunc('month', p.txn_date) = i.month_start
),

with_case as (
    select
        *,
        sum(payment_pence) over (partition by claim_id) as true_cost_pence,
        sum(payment_pence) over (
            partition by claim_id order by payment_no
            rows between unbounded preceding and current row
        ) as paid_to_date_pence
    from payments_nominal
),

case_levels as (
    select
        *,
        -- Outstanding case reserve after this payment: the moving estimate less paid to date.
        greatest(
            0,
            round(
                initial_case_2021
                + (true_cost_pence - initial_case_2021) * payment_no / payment_count
                - paid_to_date_pence
            )
        ) as outstanding_after_pence
    from with_case
),

movements as (
    select
        claim_id,
        txn_date,
        payment_no,
        payment_pence,
        outstanding_after_pence
        - coalesce(
            lag(outstanding_after_pence) over (partition by claim_id order by payment_no),
            round(initial_case_2021)
        ) as reserve_movement_pence,
        has_recovery,
        severity_pence_2021,
        payment_count
    from case_levels
),

ledger as (
    select
        c.claim_id,
        c.report_date as txn_date,
        'reserve_open' as txn_type,
        0 as seq,
        cast(round(c.severity_pence_2021 * c.case_factor) as bigint) as amount_pence
    from claims as c
    union all
    select
        claim_id,
        txn_date,
        'payment' as txn_type,
        payment_no * 2 - 1 as seq,
        cast(payment_pence as bigint) as amount_pence
    from movements
    union all
    select
        claim_id,
        txn_date,
        'reserve_change' as txn_type,
        payment_no * 2 as seq,
        cast(reserve_movement_pence as bigint) as amount_pence
    from movements
    where reserve_movement_pence <> 0
    union all
    select
        claim_id,
        txn_date + 90 as txn_date,
        'recovery' as txn_type,
        100 as seq,
        -cast(round(severity_pence_2021 * 0.3) as bigint) as amount_pence
    from movements
    where has_recovery and payment_no = payment_count
),

keyed as (
    select
        claim_id || '-' || lpad(cast(seq as varchar), 3, '0') as txn_id,
        claim_id,
        txn_date,
        txn_type,
        amount_pence,
        {{ unit_random("claim_id || seq", 'txn_mess') }} as u_mess
    from ledger
),

reversed as (
    -- A reversed payment: the original stands, a negative reversal follows, then a re-issue.
    select
        txn_id || '-R' as txn_id,
        claim_id,
        txn_date + 7 as txn_date,
        'payment_reversal' as txn_type,
        -amount_pence as amount_pence,
        txn_id as reverses_txn_id
    from keyed
    where txn_type = 'payment' and u_mess < 0.006
    union all
    select
        txn_id || '-X' as txn_id,
        claim_id,
        txn_date + 8 as txn_date,
        'payment' as txn_type,
        amount_pence,
        null as reverses_txn_id
    from keyed
    where txn_type = 'payment' and u_mess < 0.006
)

select
    txn_id,
    claim_id,
    txn_date,
    txn_type,
    amount_pence,
    cast(null as varchar) as reverses_txn_id,
    cast(txn_date as timestamp) + interval 20 hour as loaded_at
from keyed
union all
select
    txn_id,
    claim_id,
    txn_date,
    txn_type,
    amount_pence,
    reverses_txn_id,
    cast(txn_date as timestamp) + interval 20 hour as loaded_at
from reversed
union all
-- Re-sent rows: identical content, loaded again the next day.
select
    txn_id,
    claim_id,
    txn_date,
    txn_type,
    amount_pence,
    cast(null as varchar) as reverses_txn_id,
    cast(txn_date as timestamp) + interval 44 hour as loaded_at
from keyed
where u_mess > 0.985
