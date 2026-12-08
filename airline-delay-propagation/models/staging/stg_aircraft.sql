select
    tail,
    aircraft_type,
    seats,
    initial_base,
    case aircraft_type when 'E195' then 25 else 20 end as min_turn_minutes
from {{ ref('aircraft') }}
