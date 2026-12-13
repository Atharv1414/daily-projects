-- The selected ultimate per line and origin at the current valuation, on the incurred basis.
-- Mature origins use chain ladder; origins less developed than bf_threshold_developed use
-- Bornhuetter-Ferguson, because a chain-ladder CDF of 3 or more turns early noise into
-- reserve. Paid chain ladder is kept alongside as a cross-check: a big gap between paid and
-- incurred projections usually means case reserving practice has changed.
with cl as (
    select *
    from {{ ref('fct_chain_ladder') }}
    where valuation = 'current'
),

bf as (
    select *
    from {{ ref('fct_bornhuetter_ferguson') }}
    where valuation = 'current' and measure = 'incurred'
),

cells as (
    select
        line_code,
        accident_q,
        paid_gbp,
        case_outstanding_gbp,
        incurred_gbp,
        reported_claims,
        earned_premium_gbp
    from {{ ref('fct_triangle') }}
    where is_latest_diagonal
)

select
    c.line_code,
    c.accident_q,
    a.accident_quarter,
    a.accident_year,
    i.age_q,
    c.earned_premium_gbp,
    c.reported_claims,
    c.paid_gbp,
    c.case_outstanding_gbp,
    c.incurred_gbp,
    i.share_developed,
    i.ultimate_gbp as cl_incurred_ultimate_gbp,
    p.ultimate_gbp as cl_paid_ultimate_gbp,
    b.bf_ultimate_gbp,
    b.benktander_ultimate_gbp,
    b.cape_cod_ultimate_gbp,
    case
        when i.share_developed < {{ var('bf_threshold_developed') }}
            then 'bornhuetter_ferguson'
        else 'chain_ladder'
    end as selected_method,
    case
        when i.share_developed < {{ var('bf_threshold_developed') }} then b.bf_ultimate_gbp
        else i.ultimate_gbp
    end as selected_ultimate_gbp
from cells as c
inner join {{ ref('dim_accident_quarter') }} as a on c.accident_q = a.accident_q
inner join cl as i
    on c.line_code = i.line_code and c.accident_q = i.accident_q and i.measure = 'incurred'
inner join cl as p
    on c.line_code = p.line_code and c.accident_q = p.accident_q and p.measure = 'paid'
inner join bf as b on c.line_code = b.line_code and c.accident_q = b.accident_q
