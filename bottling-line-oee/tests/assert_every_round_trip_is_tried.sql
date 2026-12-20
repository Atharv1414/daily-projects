-- n formats have (n - 1)! round trips.
with expected as (
    select factorial(cast(count(distinct from_format) as integer) - 1) as routes
    from {{ ref('mart_changeover_matrix') }}
),

tried as (
    select count(*) as routes
    from {{ ref('mart_changeover_sequence') }}
)

select
    tried.routes,
    expected.routes as expected_routes
from tried
inner join expected on tried.routes <> expected.routes
