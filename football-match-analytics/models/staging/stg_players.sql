select
    player_id,
    club_id,
    squad_no,
    player_name,
    position_code,
    date_of_birth
from {{ ref('raw_players') }}
