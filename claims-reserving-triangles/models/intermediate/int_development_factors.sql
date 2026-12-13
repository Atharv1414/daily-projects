-- Development factor candidates per valuation, line, measure and development quarter:
--   vw_all      volume-weighted over every origin (the chain-ladder estimator Mack assumes)
--   vw_latest   volume-weighted over the latest N calendar diagonals (var factor_diagonals),
--               which reacts to recent changes such as claims inflation
--   simple_avg  plain mean of link ratios
--   medial_avg  mean excluding the highest and lowest ratio (needs 4+ ratios)
-- The selection is vw_latest, falling back to vw_all where recent diagonals are empty, and
-- floored at 1.0 for incurred once development is mature (dev 8+), where a factor below one is
-- usually case-reserve release noise rather than a pattern worth projecting.
with ratios as (
    select
        *,
        to_calendar_q > valuation_q - {{ var('factor_diagonals') }} as is_recent
    from {{ ref('int_link_ratios') }}
),

ranked as (
    select
        *,
        row_number() over (
            partition by valuation, line_code, measure, dev_q order by link_ratio
        ) as rank_low,
        count(*) over (partition by valuation, line_code, measure, dev_q) as n_ratios
    from ratios
),

candidates as (
    select
        valuation,
        valuation_q,
        line_code,
        measure,
        dev_q,
        count(*) as n_origins,
        sum(to_gbp) / sum(from_gbp) as vw_all,
        sum(to_gbp) filter (where is_recent)
        / nullif(sum(from_gbp) filter (where is_recent), 0) as vw_latest,
        avg(link_ratio) as simple_avg,
        case
            when max(n_ratios) >= 4
                then avg(link_ratio) filter (where rank_low > 1 and rank_low < n_ratios)
        end as medial_avg
    from ranked
    group by valuation, valuation_q, line_code, measure, dev_q
)

select
    *,
    case
        when measure = 'incurred' and dev_q >= 8 then greatest(1.0, coalesce(vw_latest, vw_all))
        else coalesce(vw_latest, vw_all)
    end as selected_factor
from candidates
