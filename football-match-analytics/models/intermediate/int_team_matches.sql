-- Team-match spine: every fixture appears twice, once from each club's point of view.
with fixtures as (
    select * from {{ ref('stg_fixtures') }}
)

select
    match_id,
    round_no,
    played_date,
    kickoff_at,
    kickoff_slot,
    home_club_id as club_id,
    away_club_id as opponent_club_id,
    true as is_home
from fixtures
union all
select
    match_id,
    round_no,
    played_date,
    kickoff_at,
    kickoff_slot,
    away_club_id as club_id,
    home_club_id as opponent_club_id,
    false as is_home
from fixtures
