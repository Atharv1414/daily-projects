-- The valuation dates the models build triangles for: the current one, and the prior valuation
-- used for actual-vs-expected. Each is a quarter end; everything later is invisible to it.
select
    'current' as valuation,
    {{ valuation_quarter() }} as valuation_q,
    cast('{{ var("valuation_date") }}' as date) as valuation_date
union all
select
    'prior' as valuation,
    {{ valuation_quarter() }} - {{ var('ave_lookback_quarters') }} as valuation_q,
    cast(
        date_trunc('quarter', cast('{{ var("valuation_date") }}' as date))
        - to_months({{ var('ave_lookback_quarters') * 3 }}) - interval 1 day as date
    ) as valuation_date
