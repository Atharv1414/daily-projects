-- Incremental event fact. Each run only processes feed rows ingested after the latest one
-- already loaded; corrections for events already in the table replace them via unique_key.
{{
    config(
        materialized='incremental',
        unique_key='event_id',
        incremental_strategy='delete+insert',
        on_schema_change='fail'
    )
}}

select
    events.event_id,
    events.event_version,
    events.match_id,
    events.period,
    events.clock_seconds,
    events.match_minute,
    events.display_minute,
    events.club_id,
    events.player_id,
    events.event_type,
    events.outcome,
    events.x_coord,
    events.y_coord,
    events.is_missing_location,
    events.is_header,
    events.is_penalty,
    events.under_pressure,
    events.is_on_ball,
    events.is_defensive_action,
    events.is_goal,
    shots.xg,
    events.ingested_at
from {{ ref('stg_match_events') }} as events
left join {{ ref('int_shots') }} as shots on events.event_id = shots.event_id
{% if is_incremental() %}
    where events.ingested_at > (select max(loaded.ingested_at) from {{ this }} as loaded)
{% endif %}
