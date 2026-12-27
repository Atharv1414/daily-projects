-- The movement table is built per meter and the settlement per region. Both must give one figure.
with settled as (
    select
        run_code,
        sum(shadow_mwh * system_price_gbp_per_mwh) as shadow_gbp
    from {{ ref('fct_settlement') }}
    group by run_code
)

select movement.*
from {{ ref('mart_run_movement') }} as movement
inner join settled on movement.to_run = settled.run_code
where abs(movement.to_gbp - settled.shadow_gbp) > 0.01
