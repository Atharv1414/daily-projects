-- The best order to run the formats in, if a line makes each one once and then starts again. A
-- recursive query walks every round trip. With four formats there are only six, so there is no
-- need for a heuristic; past about ten formats there would be.
with recursive formats as (
    select distinct from_format as format
    from {{ ref('mart_changeover_matrix') }}
),

walks as (
    select
        min(format) as first_format,
        min(format) as last_format,
        [min(format)] as route,
        0.0::double as minutes
    from formats
    union all
    select
        walks.first_format,
        legs.to_format as last_format,
        list_append(walks.route, legs.to_format) as route,
        walks.minutes + legs.adjusted_minutes as minutes
    from walks
    inner join {{ ref('mart_changeover_matrix') }} as legs on walks.last_format = legs.from_format
    where not list_contains(walks.route, legs.to_format)
),

round_trips as (
    select
        list_append(walks.route, walks.first_format) as route,
        walks.minutes + home.adjusted_minutes as minutes
    from walks
    inner join {{ ref('mart_changeover_matrix') }} as home
        on
            walks.last_format = home.from_format
            and walks.first_format = home.to_format
    where len(walks.route) = (select count(*) from formats)
)

select
    array_to_string(route, ' > ') as route,
    minutes,
    row_number() over (order by minutes, route) as route_rank,
    minutes - min(minutes) over () as minutes_over_best
from round_trips
