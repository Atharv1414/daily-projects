-- Stops under three minutes are never logged. The counter must show at least 80% of their time,
-- and not more than 110%, or slow running is being called a stop.
with truth as (
    select
        line_id,
        60.0 * count(*) as seconds
    from {{ ref('sim_minutes') }}
    where true_state = 'JAM' and logged_state = 'RUN'
    group by line_id
),

found as (
    select
        line_id,
        sum(micro_stop_seconds) as seconds
    from {{ ref('fct_shift_oee') }}
    group by line_id
)

select
    truth.line_id,
    found.seconds / truth.seconds as share_found
from truth
left join found on truth.line_id = found.line_id
where coalesce(found.seconds / truth.seconds, 0) not between 0.8 and 1.1
