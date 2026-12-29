-- A park's season total has to equal the sum of its months, or the dashboard loses its audience
-- the first time somebody adds up the columns. The grouping sets make that a property of the
-- model rather than a hope.
with months as (
    select
        season_year,
        park_key,
        sum(revenue_gbp) as revenue_gbp,
        sum(occupied_unit_nights) as occupied_unit_nights
    from {{ ref('mart_yield_summary') }}
    where is_all_grades = 1 and is_whole_season = 0 and is_all_parks = 0
    group by season_year, park_key
),

seasons as (
    select
        season_year,
        park_key,
        revenue_gbp,
        occupied_unit_nights
    from {{ ref('mart_yield_summary') }}
    where is_all_grades = 1 and is_whole_season = 1 and is_all_parks = 0
)

select
    seasons.season_year,
    seasons.park_key,
    seasons.revenue_gbp as season_revenue,
    months.revenue_gbp as months_revenue
from seasons
inner join months
    on seasons.season_year = months.season_year and seasons.park_key = months.park_key
where
    abs(seasons.revenue_gbp - months.revenue_gbp) > 1.0
    or seasons.occupied_unit_nights <> months.occupied_unit_nights
