-- The letters to write this week, most money first.
select
    meter_id,
    cause_name,
    from_date,
    to_date,
    days,
    round(overcharged_gbp, 2) as overcharged_gbp,
    round(open_gbp, 2) as open_gbp,
    next_deadline,
    next_step,
    what_to_send
from {{ ref('mart_claims') }}
where is_worth_a_letter and overcharged_gbp > 0
order by next_deadline asc nulls last, overcharged_gbp desc
