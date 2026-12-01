-- Total league points must equal 3 per decisive match plus 2 per draw.
with expected as (
    select sum(case when home_result = 'D' then 2 else {{ var('win_points') }} end) as points
    from {{ ref('fct_matches') }}
),

actual as (
    select sum(points) as points
    from {{ ref('mart_league_table') }}
)

select
    expected.points as expected_points,
    actual.points as actual_points
from expected
cross join actual
where expected.points <> actual.points
