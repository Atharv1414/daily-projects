-- Are clubs scoring more (or fewer) goals than their chances deserve?
--
-- Under the xG model each shot is a Bernoulli trial, so the expected goals are sum(xg) and the
-- variance is sum(xg * (1 - xg)). The z-score (goals - xg) / sd says whether the gap is bigger
-- than chance alone would produce; |z| > 1.96 is flagged at the 5% level.
with shots as (
    select * from {{ ref('int_shots') }}
)

select
    'club' as grain,
    shots.club_id as entity_id,
    clubs.club_name as entity_name,
    count(*) as shots,
    count_if(shots.is_goal) as goals,
    round(sum(shots.xg), 2) as xg,
    round(count_if(shots.is_goal) - sum(shots.xg), 2) as goals_minus_xg,
    round(
        (count_if(shots.is_goal) - sum(shots.xg)) / sqrt(sum(shots.xg * (1 - shots.xg))), 2
    ) as z_score,
    abs((count_if(shots.is_goal) - sum(shots.xg)) / sqrt(sum(shots.xg * (1 - shots.xg))))
    > 1.96 as is_significant
from shots
inner join {{ ref('dim_club') }} as clubs on shots.club_id = clubs.club_id
group by shots.club_id, clubs.club_name
union all
select
    'player' as grain,
    shots.player_id as entity_id,
    players.player_name || ' (' || players.club_name || ')' as entity_name,
    count(*) as shots,
    count_if(shots.is_goal) as goals,
    round(sum(shots.xg), 2) as xg,
    round(count_if(shots.is_goal) - sum(shots.xg), 2) as goals_minus_xg,
    round(
        (count_if(shots.is_goal) - sum(shots.xg)) / sqrt(sum(shots.xg * (1 - shots.xg))), 2
    ) as z_score,
    abs((count_if(shots.is_goal) - sum(shots.xg)) / sqrt(sum(shots.xg * (1 - shots.xg))))
    > 1.96 as is_significant
from shots
inner join {{ ref('dim_player') }} as players on shots.player_id = players.player_id
group by shots.player_id, players.player_name, players.club_name
having count(*) >= 20
