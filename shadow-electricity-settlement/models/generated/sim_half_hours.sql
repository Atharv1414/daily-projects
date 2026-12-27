-- What every customer really used. No feed shows this directly.
select
    meters.meter_id,
    profiles.settlement_date,
    profiles.period_no,
    round(
        meters.true_annual_kwh * profiles.share_of_year
        -- Good days and bad days, then the noise of kettles.
        * (0.75 + 0.5 * {{ rnd('meters.meter_id', 'profiles.settlement_date', "'day'") }})
        * (
            0.4
            + 1.2 * {{ rnd('meters.meter_id', 'profiles.settlement_date', 'profiles.period_no') }}
        ),
        4
    ) as kwh
from {{ ref('sim_meters') }} as meters
inner join {{ ref('raw_standard_profiles') }} as profiles
    on
        meters.region_code = profiles.region_code
        and meters.profile = profiles.profile
