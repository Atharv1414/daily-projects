-- Single empty nights wedged between full ones: the most expensive space on a holiday park.
--
-- Saturday-to-Saturday weeks and three-night weekends leave odd nights that nobody can use: a
-- guest wanting two nights cannot take one, so the night goes out empty however it is priced.
-- Finding them is a gaps-and-islands problem — runs of consecutive full nights — and the run
-- length either side of a gap is what says whether the gap is strandable or simply quiet.
with nights as (
    select
        park_id,
        unit_grade,
        season_year,
        stay_date,
        trading_week_start,
        season_band,
        units_available,
        units_occupied,
        is_full
    from {{ ref('fct_occupancy_night') }}
),

-- The classic trick: row_number minus a row_number over the matching rows only is constant
-- inside a run, so it labels the islands of full nights and the gaps between them.
islands as (
    select
        *,
        row_number() over (partition by park_id, unit_grade, season_year order by stay_date)
        - row_number() over (
            partition by park_id, unit_grade, season_year, is_full order by stay_date
        ) as island_id
    from nights
),

runs as (
    select
        park_id,
        unit_grade,
        season_year,
        island_id,
        is_full,
        min(stay_date) as run_starts_on,
        max(stay_date) as run_ends_on,
        count(*) as run_nights,
        min(trading_week_start) as trading_week_start,
        min(season_band) as season_band,
        sum(units_available - units_occupied) as empty_unit_nights
    from islands
    group by park_id, unit_grade, season_year, island_id, is_full
),

with_neighbours as (
    select
        *,
        lag(run_nights) over (
            partition by park_id, unit_grade, season_year order by run_starts_on
        ) as full_nights_before,
        lead(run_nights) over (
            partition by park_id, unit_grade, season_year order by run_starts_on
        ) as full_nights_after
    from runs
)

select
    park_id,
    unit_grade,
    season_year,
    run_starts_on as gap_starts_on,
    run_ends_on as gap_ends_on,
    run_nights as gap_nights,
    trading_week_start,
    season_band,
    empty_unit_nights,
    full_nights_before,
    full_nights_after,
    -- A one or two-night gap with full weeks either side cannot be sold to anyone wanting a
    -- normal stay. Three nights and over is a short break somebody would take.
    run_nights <= 2
    and coalesce(full_nights_before, 0) >= 3
    and coalesce(full_nights_after, 0) >= 3 as is_stranded
from with_neighbours
where not is_full
