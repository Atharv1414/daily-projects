-- The energy that entered a region never equals the sum of its meters, so everybody's volume is
-- scaled to fit. The better the reads, the closer the factor is to 1.
select
    regions.region_code,
    periods.settlement_date,
    periods.period_no,
    runs.run_code,
    round(
        1 + 0.045 / runs.run_order
        * (
            0.5 + {{ rnd('regions.region_code', 'periods.settlement_date', "'gcf'") }}
            - 0.7 * {{ rnd('regions.region_code', 'periods.settlement_date', 'periods.period_no') }}
        ),
        5
    ) as correction_factor
from {{ ref('sim_periods') }} as periods
cross join {{ ref('regions') }} as regions
cross join {{ ref('settlement_runs') }} as runs
