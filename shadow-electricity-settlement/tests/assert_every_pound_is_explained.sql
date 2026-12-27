-- The causes, worked out per meter, must add up to the difference on the bill, which is per region.
-- The bill is rounded to seven decimals of a MWh, hence the penny.
select *
from {{ ref('mart_unexplained') }}
where abs(unexplained_gbp) > 0.01
