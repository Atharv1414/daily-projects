-- One row per staffed shift. Everything is in seconds, because seconds add up: across shifts,
-- lines, products and weeks. Percentages are only formed at the moment somebody asks for one.
--
--   planned_seconds = good_seconds
--                   + breakdown + changeover + waiting + minor stops + not coded   (availability)
--                   + micro-stops + slow running                                   (performance)
--                   + start-up rejects + production rejects                        (quality)
with stopped as (
    select
        states.shift_key,
        sum(states.seconds) filter (where states.state_code = 'RUN') as run_seconds,
        sum(states.seconds) filter (where reasons.is_planned) as planned_stop_seconds,
        sum(states.seconds) filter (where reasons.loss_category = 'Breakdown') as breakdown_seconds,
        sum(states.seconds) filter (where reasons.loss_category = 'Changeover')
            as changeover_seconds,
        sum(states.seconds) filter (where reasons.loss_category = 'Waiting') as waiting_seconds,
        sum(states.seconds) filter (where reasons.loss_category = 'Minor stop')
            as minor_stop_seconds,
        sum(states.seconds) filter (where reasons.loss_category = 'Not coded') as uncoded_seconds
    from {{ ref('int_state_intervals') }} as states
    left join {{ ref('stop_reasons') }} as reasons on states.state_code = reasons.reason_code
    group by states.shift_key
),

made as (
    select
        shift_key,
        sum(units) as units,
        sum(rejects) as rejects,
        sum(output_seconds) as output_seconds,
        sum(run_seconds - output_seconds) filter (where is_micro_stop) as micro_stop_seconds,
        count(*) filter (where is_micro_stop) as micro_stops,
        sum(reject_seconds) filter (where is_startup) as startup_reject_seconds,
        sum(reject_seconds) as reject_seconds
    from {{ ref('int_running_minutes') }}
    group by shift_key
)

select
    shifts.shift_key,
    shifts.line_id,
    shifts.shift_date,
    cast(date_trunc('week', shifts.shift_date) as date) as week_start,
    shifts.shift_code,
    shifts.order_id,
    shifts.product_id,
    shifts.rate_key,
    shifts.ideal_units_per_second,
    shifts.original_units_per_second,
    shifts.contribution_pence,
    shifts.shift_seconds,
    shifts.shift_seconds - coalesce(stopped.planned_stop_seconds, 0) as planned_seconds,
    coalesce(stopped.run_seconds, 0) as run_seconds,
    coalesce(made.output_seconds, 0) as output_seconds,
    coalesce(made.output_seconds - made.reject_seconds, 0) as good_seconds,
    coalesce(stopped.breakdown_seconds, 0) as breakdown_seconds,
    coalesce(stopped.changeover_seconds, 0) as changeover_seconds,
    coalesce(stopped.waiting_seconds, 0) as waiting_seconds,
    coalesce(stopped.minor_stop_seconds, 0) as minor_stop_seconds,
    coalesce(stopped.uncoded_seconds, 0) as uncoded_seconds,
    coalesce(made.micro_stop_seconds, 0) as micro_stop_seconds,
    -- What is left of running time after output and micro-stops. Slightly negative when a crew
    -- beats the ideal rate, and left that way: hiding it would hide a wrong standard.
    coalesce(stopped.run_seconds, 0) - coalesce(made.output_seconds, 0)
    - coalesce(made.micro_stop_seconds, 0) as slow_running_seconds,
    coalesce(made.startup_reject_seconds, 0) as startup_reject_seconds,
    coalesce(made.reject_seconds, 0)
    - coalesce(made.startup_reject_seconds, 0) as production_reject_seconds,
    coalesce(made.units, 0) as units,
    coalesce(made.rejects, 0) as rejects,
    coalesce(made.micro_stops, 0) as micro_stops
from {{ ref('int_shift_orders') }} as shifts
left join stopped on shifts.shift_key = stopped.shift_key
left join made on shifts.shift_key = made.shift_key
