-- The running table after the last round must agree with the final league table.
with final_round as (
    select *
    from {{ ref('mart_table_by_round') }}
    where
        round_no = (select max(by_round.round_no) from {{ ref('mart_table_by_round') }} as by_round)
)

select final_round.club_id
from final_round
inner join {{ ref('mart_league_table') }} as league
    on final_round.club_id = league.club_id
where
    final_round.points <> league.points
    or final_round.league_position <> league.league_position
