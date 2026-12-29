-- "Are we ahead of last year?" — the group pace curve, this season against last.
select
    pace.weeks_out,
    sum(pace.nights_on_books) filter (where pace.season_year = 2026) as nights_2026,
    sum(pace.nights_on_books) filter (where pace.season_year = 2025) as nights_2025,
    round(
        100.0 * sum(pace.nights_on_books) filter (where pace.season_year = 2026)
        / nullif(sum(pace.nights_on_books) filter (where pace.season_year = 2025), 0) - 100, 1
    ) as nights_vs_stly_pct,
    round(
        100.0 * sum(pace.nights_on_books) filter (where pace.season_year = 2026)
        / nullif(sum(pace.final_nights) filter (where pace.season_year = 2026), 0), 1
    ) as pct_of_final_2026,
    round(
        100.0 * sum(pace.nights_on_books) filter (where pace.season_year = 2025)
        / nullif(sum(pace.final_nights) filter (where pace.season_year = 2025), 0), 1
    ) as pct_of_final_2025
from {{ ref('fct_pace_weekly') }} as pace
group by pace.weeks_out
order by pace.weeks_out desc
