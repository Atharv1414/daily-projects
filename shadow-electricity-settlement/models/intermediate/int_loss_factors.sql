-- Two time lines: the day a factor applies to, and the day it became known. A run may only use what
-- had been published by its cut-off, and then the newest edition of the newest valid period.
select
    runs.settlement_date,
    runs.run_code,
    factors.loss_class,
    factors.band,
    factors.loss_factor
from {{ ref('int_run_calendar') }} as runs
inner join {{ ref('raw_loss_factors') }} as factors
    on
        runs.settlement_date >= factors.valid_from
        and runs.cutoff_on >= factors.published_on
qualify row_number() over (
    partition by runs.settlement_date, runs.run_code, factors.loss_class, factors.band
    order by factors.valid_from desc, factors.published_on desc
) = 1
