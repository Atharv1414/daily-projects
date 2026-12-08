-- Delay codes rolled up per flight: what the duty manager said happened.
select
    flight_id,
    count(*) as codes_entered,
    sum(minutes) as coded_minutes,
    coalesce(sum(minutes) filter (where is_reactionary), 0) as coded_reactionary_minutes,
    coalesce(sum(minutes) filter (where cause_group = 'miscellaneous'), 0) as coded_misc_minutes,
    arg_max(cause_group, minutes) filter (
        where not is_reactionary and cause_group <> 'miscellaneous'
    ) as primary_cause,
    arg_max(is_extraordinary, minutes) filter (
        where not is_reactionary and cause_group <> 'miscellaneous'
    ) as primary_is_extraordinary
from {{ ref('stg_delay_codes') }}
group by flight_id
