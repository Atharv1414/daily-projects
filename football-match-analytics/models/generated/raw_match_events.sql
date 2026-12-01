-- The event feed as a data provider would deliver it: one row per on-ball or defensive action
-- with pitch coordinates (0-100, in the acting team's attacking direction), the player, and an
-- ingestion timestamp. Like real feeds it is messy: about 0.4% of events are delivered twice,
-- 0.3% are re-sent later as corrected version 2 rows, and 0.5% of non-shot events arrive
-- without coordinates.
with possessions as (
    select * from {{ ref('gen_possessions') }}
),

expanded as (
    select
        possessions.*,
        cast(unnest(range(possessions.n_events)) as integer) + 1 as event_no
    from possessions
),

on_ball as (
    select
        match_id,
        possession_no,
        event_no,
        period,
        club_id,
        is_home,
        clock_start_s + (event_no - 1) * clock_duration_s / n_events as clock_s,
        case
            when event_no = n_events and end_type = 'shot' then 'shot'
            when event_no = 1 and possession_no > 1 then 'ball_recovery'
            when {{ uniform("match_id, possession_no, event_no, 'carry'") }} < 0.2 then 'carry'
            else 'pass'
        end as event_type,
        case
            when event_no = n_events and end_type = 'shot' then shot_x
            else least(97.0, greatest(
                1.0,
                start_x
                + (55.0 * {{ uniform("match_id, possession_no, 'reach'") }})
                * (event_no - 1) / greatest(n_events - 1, 1)
                + 6.0 * ({{ uniform("match_id, possession_no, event_no, 'jx'") }} - 0.5)
            ))
        end as x,
        case
            when event_no = n_events and end_type = 'shot' then shot_y
            else 5.0 + 90.0 * {{ uniform("match_id, possession_no, event_no, 'y'") }}
        end as y,
        case
            when event_no = n_events and end_type = 'shot'
                then
                    case
                        when is_goal then 'goal'
                        when {{ uniform("match_id, possession_no, 'outcome'") }} < 0.45 then 'saved'
                        when {{ uniform("match_id, possession_no, 'outcome'") }} < 0.75
                            then 'off_target'
                        else 'blocked'
                    end
            when event_no = n_events and end_type = 'turnover' then 'incomplete'
            when event_no = n_events and end_type = 'out_of_play' then 'out'
            when event_no = n_events and end_type = 'offside' then 'offside'
            else 'complete'
        end as outcome,
        case when event_no = n_events and end_type = 'shot' then is_header end as is_header,
        case when event_no = n_events and end_type = 'shot' then is_penalty end as is_penalty,
        case
            when event_no = n_events and end_type = 'shot' then under_pressure
            else {{ uniform("match_id, possession_no, event_no, 'up'") }} < 0.15
        end as under_pressure
    from expanded
),

defensive as (
    -- The opponent's action that ended the possession: a tackle or interception for a turnover,
    -- or a foul committed.
    select
        possessions.match_id,
        possessions.possession_no,
        possessions.n_events + 1 as event_no,
        possessions.period,
        possessions.opponent_club_id as club_id,
        not possessions.is_home as is_home,
        possessions.clock_start_s + possessions.clock_duration_s * 0.98 as clock_s,
        case
            when possessions.end_type = 'foul' then 'foul_committed'
            when {{ uniform("possessions.match_id, possessions.possession_no, 'def'") }} < 0.5
                then 'tackle'
            else 'interception'
        end as event_type,
        100.0 - least(97.0, greatest(3.0, possessions.start_x + 25.0)) as x,
        5.0 + 90.0 * {{ uniform("possessions.match_id, possessions.possession_no, 'dy'") }} as y,
        'complete' as outcome,
        cast(null as boolean) as is_header,
        cast(null as boolean) as is_penalty,
        false as under_pressure
    from possessions
    where possessions.end_type in ('turnover', 'foul')
),

all_events as (
    select * from on_ball
    union all
    select * from defensive
),

with_slot as (
    select
        *,
        cast(floor(clock_s / 60.0) as integer) as minute_of_play,
        case
            when event_type = 'shot'
                then
                    case
                        when {{ uniform("match_id, possession_no, 'shooter'") }} < 0.6
                            then 9 + {{ rand_int("match_id, possession_no, 'shooter2'", 3) }}
                        when {{ uniform("match_id, possession_no, 'shooter'") }} < 0.9
                            then 6 + {{ rand_int("match_id, possession_no, 'shooter2'", 3) }}
                        else 2 + {{ rand_int("match_id, possession_no, 'shooter2'", 4) }}
                    end
            when event_type in ('tackle', 'interception', 'foul_committed')
                then 2 + {{ rand_int("match_id, possession_no, event_no, 'defender'", 7) }}
            when {{ uniform("match_id, possession_no, event_no, 'gk'") }} < 0.05 then 1
            else 2 + {{ rand_int("match_id, possession_no, event_no, 'passer'", 10) }}
        end as slot_no
    from all_events
),

attributed as (
    select
        with_slot.*,
        lineups.player_id,
        fixtures.played_date,
        fixtures.kickoff_time
    from with_slot
    inner join {{ ref('raw_lineups') }} as lineups
        on
            with_slot.match_id = lineups.match_id
            and with_slot.club_id = lineups.club_id
            and with_slot.slot_no = lineups.slot_no
            and with_slot.minute_of_play >= lineups.minute_on
            and with_slot.minute_of_play < coalesce(lineups.minute_off, 1000)
    inner join {{ ref('raw_fixtures') }} as fixtures
        on with_slot.match_id = fixtures.match_id
),

numbered as (
    select
        match_id * 10000
        + row_number() over (
            partition by match_id order by period, clock_s, possession_no, event_no
        ) as event_id,
        *,
        cast(played_date as timestamp)
        + cast(kickoff_time as interval)
        + to_seconds(cast(clock_s as bigint) + 90) as ingested_at
    from attributed
),

feed as (
    select
        event_id,
        1 as event_version,
        match_id,
        period,
        cast(round(clock_s) as integer) as clock_seconds,
        club_id,
        player_id,
        event_type,
        outcome,
        case
            when event_type <> 'shot' and {{ rand_int("event_id, 'nullxy'", 200) }} = 0 then null
            else round(x, 1)
        end as x,
        case
            when event_type <> 'shot' and {{ rand_int("event_id, 'nullxy'", 200) }} = 0 then null
            else round(y, 1)
        end as y,
        is_header,
        is_penalty,
        under_pressure,
        ingested_at
    from numbered
)

select * from feed
union all
-- Duplicate deliveries: identical payload, received again an hour later.
select
    event_id,
    event_version,
    match_id,
    period,
    clock_seconds,
    club_id,
    player_id,
    event_type,
    outcome,
    x,
    y,
    is_header,
    is_penalty,
    under_pressure,
    ingested_at + interval 1 hour as ingested_at
from feed
where {{ rand_int("event_id, 'dup'", 250) }} = 0
union all
-- Corrections: the provider re-codes the location the next morning (version 2 wins).
select
    event_id,
    2 as event_version,
    match_id,
    period,
    clock_seconds,
    club_id,
    player_id,
    event_type,
    outcome,
    case when event_type = 'shot' then x else round(least(99.0, coalesce(x, 50.0) + 2.5), 1) end
        as x,
    y,
    is_header,
    is_penalty,
    under_pressure,
    ingested_at + interval 18 hour as ingested_at
from feed
where {{ rand_int("event_id, 'fix'", 300) }} = 0
