-- Possession chains by gaps-and-islands: consecutive on-ball actions by the same club within a
-- half form one chain. A new chain starts whenever the acting club changes.
with on_ball as (
    select
        event_id,
        match_id,
        period,
        clock_seconds,
        club_id,
        event_type,
        x_coord
    from {{ ref('stg_match_events') }}
    where is_on_ball
),

flagged as (
    select
        *,
        case
            when
                lag(club_id) over (
                    partition by match_id, period order by clock_seconds, event_id
                ) = club_id
                then 0
            else 1
        end as starts_chain
    from on_ball
),

chained as (
    select
        *,
        sum(starts_chain) over (
            partition by match_id
            order by period, clock_seconds, event_id
            rows between unbounded preceding and current row
        ) as chain_no
    from flagged
),

shot_xg as (
    select
        event_id,
        xg,
        is_goal
    from {{ ref('int_shots') }}
)

select
    chained.match_id,
    chained.chain_no,
    any_value(chained.club_id) as club_id,
    any_value(chained.period) as period,
    min(chained.clock_seconds) as start_clock_seconds,
    max(chained.clock_seconds) as end_clock_seconds,
    max(chained.clock_seconds) - min(chained.clock_seconds) as duration_seconds,
    count(*) as n_actions,
    count_if(chained.event_type = 'pass') as n_passes,
    arg_min(chained.x_coord, chained.clock_seconds) as start_x,
    max(chained.x_coord) as furthest_x,
    count_if(chained.event_type = 'shot') > 0 as ends_in_shot,
    coalesce(sum(shot_xg.xg), 0) as chain_xg,
    coalesce(bool_or(shot_xg.is_goal), false) as ends_in_goal
from chained
left join shot_xg on chained.event_id = shot_xg.event_id
group by chained.match_id, chained.chain_no
