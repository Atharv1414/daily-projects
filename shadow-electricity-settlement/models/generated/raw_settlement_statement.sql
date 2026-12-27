-- The bill itself: volume per region, half-hour and run, to seven decimals of a MWh. The agent
-- works it out from its own detail report, with the published factors.
with readings as (
    select
        file_id,
        generate_subscripts(any_value(readings_kwh), 1) as period_no,
        unnest(any_value(readings_kwh)) as kwh
    from {{ ref('raw_read_files') }}
    group by file_id
),

charged as (
    select
        detail.settlement_date,
        detail.run_code,
        detail.loss_class,
        meters.region_code,
        profiles.period_no,
        coalesce(readings.kwh, meters.assumed_annual_kwh * profiles.share_of_year) as kwh
    from {{ ref('raw_settlement_detail') }} as detail
    inner join {{ ref('raw_registrations') }} as meters on detail.meter_id = meters.meter_id
    inner join {{ ref('raw_standard_profiles') }} as profiles
        on
            detail.settlement_date = profiles.settlement_date
            and meters.region_code = profiles.region_code
            and meters.profile = profiles.profile
    left join readings
        on
            detail.file_id = readings.file_id
            and profiles.period_no = readings.period_no
)

select
    charged.settlement_date,
    charged.run_code,
    charged.region_code,
    charged.period_no,
    round(
        sum(charged.kwh * (
            select arg_max(factors.loss_factor, (factors.valid_from, factors.published_on))
            from {{ ref('raw_loss_factors') }} as factors
            where
                factors.loss_class = charged.loss_class
                and factors.band = {{ loss_band('periods.local_hour') }}
                and factors.valid_from <= charged.settlement_date
                and factors.published_on <= runs.cutoff_on
        )) * any_value(corrections.correction_factor) / 1000.0,
        7
    ) as allocated_mwh
from charged
inner join {{ ref('sim_periods') }} as periods
    on
        charged.settlement_date = periods.settlement_date
        and charged.period_no = periods.period_no
inner join {{ ref('int_run_calendar') }} as runs
    on
        charged.settlement_date = runs.settlement_date
        and charged.run_code = runs.run_code
inner join {{ ref('raw_correction_factors') }} as corrections
    on
        charged.settlement_date = corrections.settlement_date
        and charged.period_no = corrections.period_no
        and charged.region_code = corrections.region_code
        and charged.run_code = corrections.run_code
group by all
