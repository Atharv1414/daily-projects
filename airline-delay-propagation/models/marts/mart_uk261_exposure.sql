-- Compensation exposure under UK261: arrivals 3+ hours late and cancellations with under 14
-- days' notice. Weather and air traffic control are extraordinary circumstances (no fixed
-- compensation); technical, crew, ground, passenger and unattributable causes are payable.
-- For delays the cause is the dominant root of the flight's delay, so a flight that is 3 hours
-- late because a morning fog delay rippled through the day is exempt.
with claims as (
    select
        f.flight_id,
        d.year_month,
        f.pax_booked,
        {{ uk261_amount_gbp('f.distance_km') }} as amount_per_pax_gbp,
        case
            when f.is_cancelled and f.cancel_notice_hours < 14 * 24 then 'cancellation'
            when f.is_three_hours_late then 'arrival 3h+ late'
        end as claim_type,
        case
            when f.is_cancelled then f.cancel_reason
            else f.dominant_root_cause
        end as cause,
        case
            when f.is_cancelled then f.cancel_reason = 'weather'
            else f.dominant_root_cause in ('weather', 'air traffic control')
        end as is_extraordinary
    from {{ ref('fct_flights') }} as f
    inner join {{ ref('dim_date') }} as d on f.flight_date = d.date_day
)

select
    coalesce(claim_type, 'ALL') as claim_type,
    coalesce(cause, 'ALL') as cause,
    count(*) as flights,
    sum(pax_booked) as passengers,
    bool_and(is_extraordinary) as all_extraordinary,
    sum(pax_booked * amount_per_pax_gbp) filter (where not is_extraordinary) as payable_gbp,
    sum(pax_booked * amount_per_pax_gbp) filter (where is_extraordinary) as exempt_gbp
from claims
where claim_type is not null
group by rollup(claim_type, cause)
