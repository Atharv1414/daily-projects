select
    line_id,
    line_name,
    if(runs_weekends, 'Seven days', 'Weekdays') as crewing
from {{ ref('lines') }}
