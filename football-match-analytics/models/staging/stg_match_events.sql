-- Cleans the event feed:
--   * duplicate deliveries and superseded versions are removed (latest version, then latest
--     ingestion, wins),
--   * coordinates that arrived empty are kept as null and flagged rather than guessed,
--   * goals and on-ball actions are flagged for the possession and shot models.
with source as (
    select * from {{ ref('raw_match_events') }}
),

latest as (
    select *
    from source
    qualify row_number() over (
        partition by event_id
        order by event_version desc, ingested_at desc
    ) = 1
)

select
    event_id,
    event_version,
    match_id,
    period,
    clock_seconds,
    cast(floor(clock_seconds / 60) as integer) as match_minute,
    case
        when period = 1 and clock_seconds >= 45 * 60
            then '45+' || cast(cast(floor(clock_seconds / 60) as integer) - 44 as varchar)
        when period = 2 and clock_seconds >= 90 * 60
            then '90+' || cast(cast(floor(clock_seconds / 60) as integer) - 89 as varchar)
        else cast(cast(floor(clock_seconds / 60) as integer) + 1 as varchar)
    end as display_minute,
    club_id,
    player_id,
    event_type,
    outcome,
    x as x_coord,
    y as y_coord,
    x is null or y is null as is_missing_location,
    coalesce(is_header, false) as is_header,
    coalesce(is_penalty, false) as is_penalty,
    under_pressure,
    event_type in ('pass', 'carry', 'shot', 'ball_recovery', 'tackle', 'interception')
        as is_on_ball,
    event_type in ('tackle', 'interception', 'foul_committed') as is_defensive_action,
    event_type = 'shot' and outcome = 'goal' as is_goal,
    ingested_at
from latest
