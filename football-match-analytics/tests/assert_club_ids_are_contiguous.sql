-- int_elo_ratings stores ratings in a list indexed by club_id, so ids must be exactly 1..N.
select
    count(*) as clubs,
    min(club_id) as min_id,
    max(club_id) as max_id
from {{ ref('stg_clubs') }}
having min(club_id) <> 1 or max(club_id) <> count(*) or count(distinct club_id) <> count(*)
