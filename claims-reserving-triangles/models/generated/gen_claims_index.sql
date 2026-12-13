-- Monthly claims-cost inflation index (Jan 2021 = 1.0). UK motor and home repair costs rose
-- sharply in 2022-2023 (parts, labour, used-car values); the rates below are illustrative,
-- not official statistics. Payments are inflated from the accident month to the payment month,
-- which gives the triangle a calendar-year effect that chain ladder does not model.
with months as (
    select cast(date '2021-01-01' + to_months(cast(range as integer)) as date) as month_start
    from range(0, 12 * 20)
),

rated as (
    select
        month_start,
        case
            when year(month_start) = 2021 then 0.03
            when year(month_start) = 2022 then 0.09
            when year(month_start) = 2023 then 0.11
            when year(month_start) = 2024 then 0.06
            when year(month_start) = 2025 then 0.04
            else 0.035
        end as annual_rate
    from months
)

select
    month_start,
    annual_rate,
    exp(
        coalesce(
            sum(ln(1 + annual_rate) / 12) over (
                order by month_start rows between unbounded preceding and 1 preceding
            ),
            0
        )
    ) as claims_index
from rated
