-- Recompute each CDF by multiplying factors in a recursive CTE (independent of the log-sum
-- window used in the model) and compare.
with recursive
f as (
    select
        valuation,
        line_code,
        measure,
        basis,
        dev_q,
        age_to_age,
        tail_factor,
        cdf_to_ultimate
    from {{ ref('int_cumulative_factors') }}
),

walk as (
    select
        valuation,
        line_code,
        measure,
        basis,
        dev_q as start_q,
        dev_q,
        coalesce(age_to_age, 1.0) as product
    from f
    union all
    select
        w.valuation,
        w.line_code,
        w.measure,
        w.basis,
        w.start_q,
        n.dev_q,
        w.product * coalesce(n.age_to_age, 1.0) as product
    from walk as w
    inner join f as n
        on
            w.valuation = n.valuation
            and w.line_code = n.line_code
            and w.measure = n.measure
            and w.basis = n.basis
            and n.dev_q = w.dev_q + 1
),

products as (
    select
        valuation,
        line_code,
        measure,
        basis,
        start_q,
        arg_max(product, dev_q) as product
    from walk
    group by valuation, line_code, measure, basis, start_q
)

select
    f.*,
    p.product * f.tail_factor as recomputed
from f
inner join products as p
    on
        f.valuation = p.valuation
        and f.line_code = p.line_code
        and f.measure = p.measure
        and f.basis = p.basis
        and f.dev_q = p.start_q
where abs(f.cdf_to_ultimate - p.product * f.tail_factor) > 1e-9 * f.cdf_to_ultimate
