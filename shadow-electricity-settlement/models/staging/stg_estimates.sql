-- What a day's use is taken to be when there is no read: typical shape times assumed yearly use.
select
    registrations.meter_id,
    profiles.settlement_date,
    profiles.period_no,
    registrations.assumed_annual_kwh * profiles.share_of_year as kwh
from {{ ref('raw_registrations') }} as registrations
inner join {{ ref('raw_standard_profiles') }} as profiles
    on
        registrations.region_code = profiles.region_code
        and registrations.profile = profiles.profile
