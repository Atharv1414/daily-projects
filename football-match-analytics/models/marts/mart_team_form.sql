-- Streaks with gaps-and-islands: consecutive matches sharing the same "unbeaten" (or "winless")
-- state form one island; the difference of two row_numbers identifies it.
with matches as (
    select
        club_id,
        club_match_no,
        result,
        xg_for - xg_against as xg_difference,
        result <> 'L' as is_unbeaten,
        result <> 'W' as is_winless
    from {{ ref('fct_team_matches') }}
),

islands as (
    select
        *,
        club_match_no
        - row_number() over (partition by club_id, is_unbeaten order by club_match_no)
            as unbeaten_island,
        club_match_no
        - row_number() over (partition by club_id, is_winless order by club_match_no)
            as winless_island
    from matches
),

unbeaten_runs as (
    select
        club_id,
        max(run_length) as longest_unbeaten_run
    from (
        select
            club_id,
            count(*) as run_length
        from islands
        where is_unbeaten
        group by club_id, unbeaten_island
    )
    group by club_id
),

winless_runs as (
    select
        club_id,
        max(run_length) as longest_winless_run
    from (
        select
            club_id,
            count(*) as run_length
        from islands
        where is_winless
        group by club_id, winless_island
    )
    group by club_id
),

last_five as (
    select
        club_id,
        string_agg(result, '' order by club_match_no) as last_five_results,
        round(sum(xg_difference), 2) as last_five_xg_difference
    from (
        select *
        from matches
        qualify row_number() over (partition by club_id order by club_match_no desc) <= 5
    )
    group by club_id
)

select
    clubs.club_id,
    clubs.club_name,
    coalesce(unbeaten_runs.longest_unbeaten_run, 0) as longest_unbeaten_run,
    coalesce(winless_runs.longest_winless_run, 0) as longest_winless_run,
    last_five.last_five_results,
    last_five.last_five_xg_difference
from {{ ref('dim_club') }} as clubs
left join unbeaten_runs on clubs.club_id = unbeaten_runs.club_id
left join winless_runs on clubs.club_id = winless_runs.club_id
left join last_five on clubs.club_id = last_five.club_id
