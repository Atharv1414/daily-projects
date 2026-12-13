-- Tail factor beyond the oldest development quarter, from an exponential decay fitted to the
-- selected factors: ln(f - 1) = a + b * dev, over development quarters 4+ where f > 1.0005.
-- The fitted curve is then extended 40 quarters past the triangle and multiplied out. If the
-- fit does not decay (b >= 0) or has fewer than three points, the tail is 1.0 and flagged.
with points as (
    select
        valuation,
        line_code,
        measure,
        dev_q,
        ln(selected_factor - 1) as y
    from {{ ref('int_development_factors') }}
    where dev_q >= 4 and selected_factor > 1.0005
),

fits as (
    select
        valuation,
        line_code,
        measure,
        count(*) as n_points,
        regr_slope(y, dev_q) as slope,
        regr_intercept(y, dev_q) as intercept,
        regr_r2(y, dev_q) as r_squared
    from points
    group by valuation, line_code, measure
),

last_dev as (
    select
        valuation,
        line_code,
        measure,
        max(dev_q) + 1 as oldest_dev
    from {{ ref('int_development_factors') }}
    group by valuation, line_code, measure
),

extended as (
    select
        l.valuation,
        l.line_code,
        l.measure,
        sum(ln(1 + exp(f.intercept + f.slope * (l.oldest_dev + e.range)))) as log_tail
    from last_dev as l
    inner join fits as f
        on l.valuation = f.valuation and l.line_code = f.line_code and l.measure = f.measure
    cross join range(0, 40) as e
    where f.slope < 0 and f.n_points >= 3
    group by l.valuation, l.line_code, l.measure
)

select
    l.valuation,
    l.line_code,
    l.measure,
    l.oldest_dev,
    f.n_points,
    f.slope,
    f.r_squared,
    coalesce(exp(e.log_tail), 1.0) as tail_factor,
    e.log_tail is null as tail_defaulted
from last_dev as l
left join fits as f
    on l.valuation = f.valuation and l.line_code = f.line_code and l.measure = f.measure
left join extended as e
    on l.valuation = e.valuation and l.line_code = e.line_code and l.measure = e.measure
