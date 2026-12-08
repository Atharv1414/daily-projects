-- Delay codes mapped to cause groups. Codes 93 (aircraft rotation) is reactionary delay;
-- 71 (weather) and 81 (ATC) count as extraordinary circumstances for UK261.
select
    delay_code_id,
    flight_id,
    delay_code,
    minutes,
    case
        when delay_code = '93' then 'reactionary'
        when delay_code between '11' and '19' then 'passengers and baggage'
        when delay_code between '31' and '39' then 'ground handling'
        when delay_code between '41' and '48' then 'technical'
        when delay_code between '61' and '69' then 'crew'
        when delay_code between '71' and '79' then 'weather'
        when delay_code between '81' and '89' then 'air traffic control'
        else 'miscellaneous'
    end as cause_group,
    delay_code = '93' as is_reactionary,
    delay_code between '71' and '79' or delay_code between '81' and '89' as is_extraordinary
from {{ ref('raw_delay_codes') }}
