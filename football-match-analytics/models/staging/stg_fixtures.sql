select
    match_id,
    competition,
    round_no,
    home_club_id,
    away_club_id,
    scheduled_date,
    played_date,
    cast(played_date as timestamp) + cast(kickoff_time as interval) as kickoff_at,
    was_postponed,
    attendance,
    case
        when dayofweek(played_date) between 1 and 5 then 'midweek'
        when kickoff_time = '12:30' then 'early'
        when kickoff_time = '17:30' then 'late'
        else 'saturday_3pm'
    end as kickoff_slot
from {{ ref('raw_fixtures') }}
