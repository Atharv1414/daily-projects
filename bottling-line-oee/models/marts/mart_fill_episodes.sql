-- Signals close together are one problem, not many. Signals no more than four checks apart are
-- joined into an episode (gaps and islands), so that a shift manager sees a short list.
with signals as (
    select
        *,
        coalesce(check_no - lag(check_no) over (partition by line_id order by check_no) > 4, true)
            as starts_episode
    from {{ ref('mart_fill_control') }}
    where mean_signal
),

numbered as (
    select
        *,
        count_if(starts_episode) over (partition by line_id order by check_no) as episode
    from signals
)

select
    line_id,
    episode,
    min(checked_utc) as first_signal_utc,
    max(checked_utc) as last_signal_utc,
    count(*) as signals,
    avg(mean_ml) as mean_ml,
    avg(mean_ml - centre_ml) as shift_ml,
    count_if(rule_1) as beyond_limits
from numbered
group by line_id, episode
