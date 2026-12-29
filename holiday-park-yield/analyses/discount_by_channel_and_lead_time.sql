-- Where the money goes: discount and realised rate by channel and how far ahead people book.
select
    channel,
    case
        when booking_lead_days <= 7 then '0-1 weeks'
        when booking_lead_days <= 56 then '1-8 weeks'
        when booking_lead_days <= 140 then '8-20 weeks'
        else 'over 20 weeks'
    end as lead_band,
    count(*) as bookings,
    round(avg(discount_pct), 1) as avg_discount_pct,
    round(avg(nightly_gbp), 2) as avg_nightly_gbp,
    round(avg(nights), 1) as avg_nights,
    round(100.0 * count(*) filter (where has_promo) / count(*), 1) as promo_share_pct
from {{ ref('fct_booking') }}
where not is_cancelled
group by
    channel,
    case
        when booking_lead_days <= 7 then '0-1 weeks'
        when booking_lead_days <= 56 then '1-8 weeks'
        when booking_lead_days <= 140 then '8-20 weeks'
        else 'over 20 weeks'
    end
order by channel, lead_band
