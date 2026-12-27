-- The work list: one row per meter, cause and unbroken stretch of days that is still wrong in the
-- latest run. The final run is the last chance for the normal process to put a day right.
with latest_run as (
    select
        settlement_date,
        max_by(run_code, run_order) as run_code
    from {{ ref('int_run_calendar') }}
    group by settlement_date
),

final_run as (
    select
        days.settlement_date,
        published.calendar_date as final_run_on
    from latest_run as days
    inner join
        {{ ref('int_working_days') }} as settled
        on days.settlement_date = settled.calendar_date
    cross join {{ ref('settlement_runs') }} as runs
    inner join {{ ref('int_working_days') }} as published
        on
            settled.working_day_no + runs.working_days = published.working_day_no
            and published.is_working_day
    where runs.run_code = 'RF'
),

still_wrong as (
    select
        differences.*,
        final_run.final_run_on,
        -- Consecutive days minus their rank give the same date, which names the stretch.
        differences.settlement_date - cast(row_number() over (
            partition by differences.meter_id, differences.cause_code
            order by differences.settlement_date
        ) as integer) as stretch
    from {{ ref('fct_difference') }} as differences
    inner join latest_run
        on
            differences.settlement_date = latest_run.settlement_date
            and differences.run_code = latest_run.run_code
    inner join final_run on differences.settlement_date = final_run.settlement_date
),

claims as (
    select
        meter_id,
        cause_code,
        min(settlement_date) as from_date,
        max(settlement_date) as to_date,
        count(*) as days,
        sum(overcharged_mwh) as overcharged_mwh,
        sum(overcharged_gbp) as overcharged_gbp,
        coalesce(sum(overcharged_gbp) filter (
            where final_run_on > date '{{ var("as_at") }}'
        ), 0) as open_gbp,
        min(final_run_on) filter (where final_run_on > date '{{ var("as_at") }}') as next_deadline
    from still_wrong
    group by meter_id, cause_code, stretch
)

select
    claims.*,
    causes.cause_name,
    causes.what_to_send,
    claims.overcharged_gbp - claims.open_gbp as after_final_run_gbp,
    abs(claims.overcharged_gbp) >= {{ var('materiality_gbp') }} as is_worth_a_letter,
    case
        when claims.overcharged_gbp < 0 then 'tell the agent: we owe'
        when claims.next_deadline is null then 'raise a formal dispute'
        else 'correct in the next run'
    end as next_step
from claims
inner join {{ ref('causes') }} as causes on claims.cause_code = causes.cause_code
