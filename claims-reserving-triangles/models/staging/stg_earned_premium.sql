select
    line_code,
    accident_q,
    earned_premium_pence
from {{ ref('raw_earned_premium') }}
