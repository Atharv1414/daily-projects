-- One row per claim: the latest extract wins, line codes are normalised, and a missing region
-- becomes 'Unknown' rather than dropping the claim (it still costs money).
with ranked as (
    select
        *,
        row_number() over (partition by claim_id order by extracted_at desc) as extract_rank
    from {{ ref('raw_claims') }}
)

select
    claim_id,
    lower(trim(line_code)) as line_code,
    accident_date,
    report_date,
    {{ quarter_index('accident_date') }} as accident_q,
    {{ quarter_index('report_date') }} as report_q,
    date_diff('day', accident_date, report_date) as report_lag_days,
    coalesce(region, 'Unknown') as region,
    cat_code,
    cat_code is not null as is_catastrophe
from ranked
where extract_rank = 1
