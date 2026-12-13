-- Staging must hold exactly one row per distinct raw txn_id (for claims that exist).
with raw_ids as (
    select count(distinct t.txn_id) as n
    from {{ ref('raw_claim_transactions') }} as t
    inner join {{ ref('stg_claims') }} as c on t.claim_id = c.claim_id
),

staged as (
    select count(*) as n from {{ ref('stg_claim_transactions') }}
)

select
    raw_ids.n as raw_distinct,
    staged.n as staged_rows
from raw_ids
cross join staged
where raw_ids.n <> staged.n
