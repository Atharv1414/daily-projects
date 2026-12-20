-- One row per staffed shift with its true start and end in UTC. The night shift that contains the
-- October clock change is nine hours long, and the planned time must say so.
select
    rota.line_id,
    rota.shift_date,
    rota.shift_code,
    format('{}-{}-{}', rota.line_id, strftime(rota.shift_date, '%Y%m%d'), rota.shift_code)
        as shift_key,
    {{ shift_start_utc('rota.shift_date', 'patterns') }} as start_utc,
    {{ shift_end_utc('rota.shift_date', 'patterns') }} as end_utc,
    date_diff('second', start_utc, end_utc) as shift_seconds
from {{ ref('raw_rota') }} as rota
inner join {{ ref('shift_patterns') }} as patterns on rota.shift_code = patterns.shift_code
