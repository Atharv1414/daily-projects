-- Energy bought in advance: a forecast of each day that is up to 8% out either way.
select
    profiles.settlement_date,
    profiles.period_no,
    round(
        sum(meters.true_annual_kwh * profiles.share_of_year) * 1.075 / 1000.0
        * (0.92 + 0.16 * {{ rnd('profiles.settlement_date', "'forecast'") }}),
        4
    ) as contracted_mwh
from {{ ref('sim_meters') }} as meters
inner join {{ ref('raw_standard_profiles') }} as profiles
    on
        meters.region_code = profiles.region_code
        and meters.profile = profiles.profile
        and meters.supply_from <= profiles.settlement_date
        and (meters.supply_to is null or meters.supply_to > profiles.settlement_date)
group by profiles.settlement_date, profiles.period_no
