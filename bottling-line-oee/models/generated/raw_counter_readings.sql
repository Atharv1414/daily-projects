-- The two counters on each line, read once a minute. They are 16 bits wide, so they go back to 0
-- after 65,535, and a filler breakdown restarts the PLC, which also sets them to 0.
-- Some readings are lost, some arrive twice and some arrive a day late.
with resets as (
    select
        *,
        true_state = 'BRK_FILLER'
        and lag(true_state, 1, '') over (partition by line_id order by minute_utc)
        <> 'BRK_FILLER' as is_reset
    from {{ ref('sim_minutes') }}
),

sessions as (
    select
        *,
        count_if(is_reset) over (partition by line_id order by minute_utc) as session_no
    from resets
),

counters as (
    select
        line_id,
        minute_utc + interval 1 minute as read_utc,
        cast(sum(units) over session_so_far % {{ var('counter_modulus') }} as integer)
            as unit_counter,
        cast(sum(rejects) over session_so_far % {{ var('counter_modulus') }} as integer)
            as reject_counter
    from sessions
    window session_so_far as (
        partition by line_id, session_no order by minute_utc
        rows between unbounded preceding and current row
    )
),

arrived as (
    select
        *,
        read_utc + if(
            hash(line_id, read_utc, 'late') % 1000 < 3, interval 26 hour, interval 3 second
        ) as received_utc
    from counters
    where hash(line_id, read_utc, 'lost') % 1000 >= 4
)

select * from arrived
union all
select * replace (received_utc + interval 5 second as received_utc)
from arrived
where hash(line_id, read_utc, 'twice') % 1000 < 5
