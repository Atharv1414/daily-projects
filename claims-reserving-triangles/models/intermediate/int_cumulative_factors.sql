-- Cumulative development factor (CDF) to ultimate for each development quarter: the product of
-- every selected age-to-age factor from that age onwards, times the tail. Products are taken in
-- log space with a reverse running sum. A cell at the oldest age has CDF = tail.
-- Both bases are produced: 'selected' (latest diagonals) and 'mack' (all origins, no tail),
-- because Mack's error formula is only valid for the all-origin estimator.
with basis_list as (
    select 'selected' as basis
    union all
    select 'mack' as basis
),

factors as (
    select
        valuation,
        line_code,
        measure,
        dev_q,
        selected_factor as factor,
        'selected' as basis
    from {{ ref('int_development_factors') }}
    union all
    select
        valuation,
        line_code,
        measure,
        dev_q,
        vw_all as factor,
        'mack' as basis
    from {{ ref('int_development_factors') }}
),

ages as (
    -- Every age that occurs on a diagonal, including the oldest, which has no factor of its own.
    select distinct
        valuation,
        line_code,
        measure,
        dev_q
    from {{ ref('int_triangle_long') }}
),

bases as (
    select
        a.*,
        b.basis
    from ages as a
    cross join basis_list as b
),

products as (
    select
        a.valuation,
        a.line_code,
        a.measure,
        a.basis,
        a.dev_q,
        f.factor as age_to_age,
        coalesce(
            sum(ln(f.factor)) over (
                partition by a.valuation, a.line_code, a.measure, a.basis
                order by a.dev_q desc
                rows between unbounded preceding and current row
            ),
            0
        ) as log_cdf_to_oldest
    from bases as a
    left join factors as f
        on
            a.valuation = f.valuation
            and a.line_code = f.line_code
            and a.measure = f.measure
            and a.basis = f.basis
            and a.dev_q = f.dev_q
)

select
    p.valuation,
    p.line_code,
    p.measure,
    p.basis,
    p.dev_q,
    p.age_to_age,
    case when p.basis = 'selected' then t.tail_factor else 1.0 end as tail_factor,
    exp(p.log_cdf_to_oldest)
    * case when p.basis = 'selected' then t.tail_factor else 1.0 end as cdf_to_ultimate
from products as p
inner join {{ ref('int_tail_factors') }} as t
    on p.valuation = t.valuation and p.line_code = t.line_code and p.measure = t.measure
