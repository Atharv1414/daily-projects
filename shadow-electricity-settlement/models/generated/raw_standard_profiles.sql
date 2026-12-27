-- Published typical shape of use. Its values for a day add up to 1/365 of a year, more or less with
-- the weather. An estimate is this shape times the customer's assumed yearly use.
with shapes as (
    select
        periods.settlement_date,
        periods.period_no,
        regions.region_code,
        profiles.profile,
        greatest(0, 14 - weather.mean_temperature_c) as cold,
        case profiles.profile
            when 'home'
                then
                    0.45 + 0.75 * exp(-pow(periods.local_hour - 7.5, 2) / 3.5)
                    + 1.55 * exp(-pow(periods.local_hour - 18.5, 2) / 7.0)
                    + if(periods.is_weekend, 0.25, 0)
            when 'electric_car'
                then
                    0.35 + 1.1 * exp(-pow(periods.local_hour - 18.5, 2) / 7.0)
                    + if(periods.local_hour < 4.5, 2.9, 0)
            when 'heat_pump'
                then
                    0.7 + 0.6 * exp(-pow(periods.local_hour - 6.5, 2) / 6.0)
                    + 0.9 * exp(-pow(periods.local_hour - 18.0, 2) / 8.0)
            when 'shop'
                then
                    0.35
                    + if(periods.local_hour between 8 and 18.5, if(periods.is_weekend, 1.1, 1.6), 0)
            else 0.7 + if(periods.local_hour between 6 and 21.5 and not periods.is_weekend, 0.75, 0)
        end as shape
    from {{ ref('sim_periods') }} as periods
    cross join {{ ref('regions') }} as regions
    cross join (
        values ('home'), ('electric_car'), ('heat_pump'), ('shop'), ('factory')
    ) as profiles (profile)
    inner join {{ ref('sim_weather') }} as weather
        on
            periods.settlement_date = weather.settlement_date
            and regions.region_code = weather.region_code
)

select
    settlement_date,
    period_no,
    region_code,
    profile,
    shape
    * (1 + cold * case profile when 'heat_pump' then 0.16 when 'factory' then 0 else 0.02 end)
    / (365 * 48) as share_of_year
from shapes
