-- Simulated claim register for Fellmoor Mutual (a fictional UK motor and home insurer).
-- This is the whole simulated universe, including claims reported after the valuation date
-- (true IBNR) so that the hindsight mart can score each reserving method. The reserving models
-- only ever see what staging exposes as at a valuation date.
-- Messiness on purpose: about 0.5% of claims are re-sent by the source system (same claim_id,
-- later extracted_at), line codes arrive in mixed case with stray spaces, 1% have no region,
-- and a January 2024 windstorm adds a burst of home buildings claims.
with numbers as (
    select range as n
    from range(1, {{ var('claim_count') }} + 1)
),

drawn as (
    select
        n,
        {{ unit_random('n', 'lob') }} as u_lob,
        {{ unit_random('n', 'acc') }} as u_acc,
        {{ unit_random('n', 'storm') }} as u_storm,
        {{ unit_random('n', 'region') }} as u_region,
        {{ unit_random('n', 'pay_count') }} as u_pay_count,
        {{ unit_random('n', 'case_noise') }} as u_case_noise,
        {{ unit_random('n', 'recovery') }} as u_recovery,
        {{ unit_random('n', 'messy') }} as u_messy,
        {{ normal_random('n', 'severity', 0, 1) }} as z_severity,
        -ln(1.0 - {{ unit_random('n', 'report_lag') }}) as e_report,
        -ln(1.0 - {{ unit_random('n', 'settle_lag') }}) as e_settle
    from numbers
),

with_line as (
    select
        *,
        case
            when u_lob < 0.45 then 'motor_own_damage'
            when u_lob < 0.60 then 'motor_bodily_injury'
            when u_lob < 0.80 then 'home_buildings'
            else 'home_contents'
        end as line_code
    from drawn
),

parameterised as (
    select
        *,
        -- Mean days from accident to report, mean days from report to settlement,
        -- median severity in 2021 pounds, log-scale spread, and case-reserve bias at notification.
        case line_code
            when 'motor_own_damage' then 12 when 'motor_bodily_injury' then 140
            when 'home_buildings' then 25 else 9
        end as mean_report_days,
        case line_code
            when 'motor_own_damage' then 70 when 'motor_bodily_injury' then 650
            when 'home_buildings' then 170 else 35
        end as mean_settle_days,
        case line_code
            when 'motor_own_damage' then 2200 when 'motor_bodily_injury' then 9000
            when 'home_buildings' then 3800 else 900
        end as median_gbp,
        case line_code
            when 'motor_own_damage' then 0.8 when 'motor_bodily_injury' then 1.1
            when 'home_buildings' then 1.0 else 0.7
        end as sigma,
        case line_code
            when 'motor_own_damage' then 0.95 when 'motor_bodily_injury' then 0.70
            when 'home_buildings' then 0.85 else 1.05
        end as case_bias,
        case line_code
            when 'motor_own_damage' then 1 + cast(floor(u_pay_count * 2) as integer)
            when 'motor_bodily_injury' then 2 + cast(floor(u_pay_count * 5) as integer)
            when 'home_buildings' then 1 + cast(floor(u_pay_count * 4) as integer)
            else 1
        end as payment_count
    from with_line
),

dated as (
    select
        *,
        case
            when line_code = 'home_buildings' and u_storm < 0.04
                then date '2024-01-21' + cast(floor(u_storm * 75) as integer)
            else date '2021-01-01' + cast(
                floor(
                    u_acc
                    * date_diff(
                        'day', date '2021-01-01', cast('{{ var("valuation_date") }}' as date)
                    )
                ) as integer
            )
        end as accident_date
    from parameterised
),

claims as (
    select
        n,
        'FM-' || lpad(cast(n as varchar), 7, '0') as claim_id,
        line_code,
        accident_date,
        accident_date + cast(floor(e_report * mean_report_days) as integer) as report_date,
        cast(floor(e_settle * mean_settle_days) as integer) + 1 as settle_days,
        payment_count,
        round(median_gbp * exp(sigma * z_severity) * 100) as severity_pence_2021,
        case_bias * (0.8 + 0.4 * u_case_noise) as case_factor,
        line_code = 'motor_own_damage' and u_recovery < 0.15 as has_recovery,
        case
            when line_code = 'home_buildings' and u_storm < 0.04 then 'STORM-2401'
        end as cat_code,
        case
            when u_region < 0.01 then null
            when u_region < 0.15 then 'London'
            when u_region < 0.27 then 'South East'
            when u_region < 0.40 then 'Midlands'
            when u_region < 0.52 then 'North West'
            when u_region < 0.62 then 'Yorkshire'
            when u_region < 0.68 then 'North East'
            when u_region < 0.77 then 'South West'
            when u_region < 0.86 then 'Scotland'
            when u_region < 0.92 then 'Wales'
            else 'East'
        end as region,
        u_messy
    from dated
)

select
    claim_id,
    case
        when u_messy < 0.03 then upper(line_code)
        when u_messy < 0.05 then ' ' || line_code || ' '
        else line_code
    end as line_code,
    accident_date,
    report_date,
    settle_days,
    payment_count,
    cast(severity_pence_2021 as bigint) as severity_pence_2021,
    case_factor,
    has_recovery,
    cat_code,
    region,
    cast(report_date as timestamp) + interval 2 hour as extracted_at
from claims
union all
-- Source re-sends: the same claim again, extracted a day later.
select
    claim_id,
    line_code,
    accident_date,
    report_date,
    settle_days,
    payment_count,
    cast(severity_pence_2021 as bigint) as severity_pence_2021,
    case_factor,
    has_recovery,
    cat_code,
    region,
    cast(report_date as timestamp) + interval 26 hour as extracted_at
from claims
where u_messy > 0.995
