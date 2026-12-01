select
    players.player_id,
    players.player_name,
    players.club_id,
    clubs.club_name,
    players.squad_no,
    players.position_code,
    case players.position_code
        when 'GK' then 'Goalkeeper'
        when 'DF' then 'Defender'
        when 'MF' then 'Midfielder'
        else 'Forward'
    end as position_name,
    players.date_of_birth,
    date_diff('year', players.date_of_birth, date '{{ var("season_start") }}')
        as age_at_season_start
from {{ ref('stg_players') }} as players
inner join {{ ref('stg_clubs') }} as clubs on players.club_id = clubs.club_id
