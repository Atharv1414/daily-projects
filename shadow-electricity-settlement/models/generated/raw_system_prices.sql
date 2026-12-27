-- The price for being short or long, per half-hour: cheap at night, dear at tea time, with a few
-- spikes on still evenings and a few negative prices on windy nights.
select
    settlement_date,
    period_no,
    round(case
        when
            local_hour between 16.5 and 19 and {{ rnd('settlement_date', "'spike'") }} < 0.12
            then 260 + 420 * {{ rnd('settlement_date', 'period_no', "'spike'") }}
        when
            local_hour < 6 and {{ rnd('settlement_date', "'windy'") }} < 0.14
            then -45 * {{ rnd('settlement_date', 'period_no', "'windy'") }}
        else
            62 + 48 * exp(-pow(local_hour - 18, 2) / 5.0) - if(local_hour < 6, 20, 0)
            + 30 * ({{ rnd('settlement_date', "'level'") }} - 0.5)
            + 14 * ({{ rnd('settlement_date', 'period_no', "'price'") }} - 0.5)
    end, 2) as system_price_gbp_per_mwh
from {{ ref('sim_periods') }}
