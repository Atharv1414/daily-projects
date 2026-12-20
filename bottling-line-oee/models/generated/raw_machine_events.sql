-- Change-of-state messages from the line terminals, as they arrive: some twice, some with the
-- reason filled in later as a second version, and some 'OFF' messages
-- at the end of a run never sent.
with changes as (
    select
        line_id,
        minute_utc + to_seconds(cast(change_second as bigint)) as event_utc,
        logged_state as state_code
    from {{ ref('sim_minutes') }}
    qualify
        m = 0
        or logged_state <> lag(logged_state) over (partition by line_id, start_utc order by m)
),

shift_ends as (
    select distinct
        line_id,
        end_utc as event_utc,
        'OFF' as state_code
    from {{ ref('sim_minutes') }}
),

switched_off as (
    -- A line that goes straight into the next shift is never switched off.
    select shift_ends.*
    from shift_ends
    left join changes
        on
            shift_ends.line_id = changes.line_id
            and shift_ends.event_utc = changes.event_utc
    where
        changes.line_id is null
        and hash(shift_ends.line_id, shift_ends.event_utc, 'lost') % 100 >= 4
),

events as (
    select
        *,
        format('L{}-{}', line_id, cast(epoch(event_utc) as bigint)) as event_id,
        not list_contains(['RUN', 'OFF', 'MEAL', 'CIP'], state_code) as needs_reason
    from (
        select * from changes
        union all
        select * from switched_off
    )
),

versions as (
    select
        event_id,
        1 as version,
        line_id,
        event_utc,
        if(needs_reason and hash(event_id, 'uncoded') % 100 < 9, 'UNKNOWN', state_code)
            as state_code,
        event_utc + to_seconds(cast(2 + hash(event_id, 'delay') % 40 as bigint)) as received_utc
    from events
    union all
    -- Most missing reasons are filled in at the end of the shift. The rest stay unknown.
    select
        event_id,
        2 as version,
        line_id,
        event_utc,
        state_code,
        event_utc + to_hours(cast(1 + hash(event_id, 'recode') % 9 as bigint)) as received_utc
    from events
    where
        needs_reason
        and hash(event_id, 'uncoded') % 100 < 9
        and hash(event_id, 'recoded') % 100 < 70
)

select * from versions
union all
select * replace (received_utc + interval 7 second as received_utc)
from versions
where hash(event_id, version, 'twice') % 100 < 2
