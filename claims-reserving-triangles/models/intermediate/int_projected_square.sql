-- Completes each triangle to a square: every origin is rolled forward one development quarter
-- at a time from its latest diagonal with a recursive CTE, using the age-to-age factor of the
-- basis. Actual cells are kept as they are. Mack needs the projected cells, and actual-vs-
-- expected needs the prior valuation's projection of the next four quarters.
with recursive
basis_list as (
    select 'selected' as basis
    union all
    select 'mack' as basis
),

factors as (
    select
        valuation,
        line_code,
        measure,
        basis,
        dev_q,
        age_to_age
    from {{ ref('int_cumulative_factors') }}
    where age_to_age is not null
),

max_age as (
    select
        valuation,
        max(dev_q) as oldest_dev
    from {{ ref('int_triangle_long') }}
    group by valuation
),

latest as (
    select
        t.valuation,
        t.line_code,
        t.measure,
        b.basis,
        t.accident_q,
        t.dev_q,
        t.value_gbp,
        false as is_projected
    from {{ ref('int_triangle_long') }} as t
    cross join basis_list as b
    where t.is_latest_diagonal
),

projection as (
    select * from latest
    union all
    select
        p.valuation,
        p.line_code,
        p.measure,
        p.basis,
        p.accident_q,
        p.dev_q + 1 as dev_q,
        p.value_gbp * f.age_to_age as value_gbp,
        true as is_projected
    from projection as p
    inner join factors as f
        on
            p.valuation = f.valuation
            and p.line_code = f.line_code
            and p.measure = f.measure
            and p.basis = f.basis
            and p.dev_q = f.dev_q
    inner join max_age as m on p.valuation = m.valuation
    where p.dev_q < m.oldest_dev
),

actuals as (
    select
        t.valuation,
        t.line_code,
        t.measure,
        b.basis,
        t.accident_q,
        t.dev_q,
        t.value_gbp,
        false as is_projected
    from {{ ref('int_triangle_long') }} as t
    cross join basis_list as b
    where not t.is_latest_diagonal
)

select * from projection
union all
select * from actuals
