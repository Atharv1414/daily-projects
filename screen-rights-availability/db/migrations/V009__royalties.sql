-- When a licensee pays, the producers' share has to be worked out. A producer who took an advance
-- is paid nothing more until its share has covered it.
create table receipt (
    receipt_id integer generated always as identity primary key,
    deal_id integer not null references deal (deal_id),
    received_on date not null,
    amount_pence bigint not null check (amount_pence <> 0)
);
create index receipt_deal_idx on receipt (deal_id);

-- Splits an amount by weight into whole pence that add up to it exactly: round down, then give the
-- pence left over to the largest remainders.
create function split_pence(p_amount bigint, p_weights numeric []) returns bigint []
language sql
immutable
strict
as $$
    with share as (
        select
            i,
            abs(p_amount) * w / nullif(sum(w) over (), 0) as exact
        from unnest(p_weights) with ordinality as u (w, i)
    ),
    ranked as (
        select
            i,
            floor(exact) as base,
            row_number() over (order by exact - floor(exact) desc, i) as place,
            abs(p_amount) - sum(floor(exact)) over () as spare
        from share
    )
    select array_agg(
        (sign(p_amount) * (base + case when place <= spare then 1 else 0 end))::bigint order by i
    )
    from ranked;
$$;

-- Each receipt split over the deal's lines by fee, then over the acquisitions behind each line by
-- how many of its cells each one supplies.
create view receipt_share as
with source as (
    select
        l.deal_id,
        l.line_id,
        a.acquisition_id,
        l.fee_pence,
        count(*) as cells
    from claim as c
    inner join deal_line as l on c.line_id = l.line_id
    inner join work_leaf as wl on c.work_id = wl.work_id
    inner join acquisition as a on wl.ancestor_id = a.work_id and c.period && a.period
    inner join media_leaf as mt on a.media_id = mt.ancestor_id and c.media_id = mt.media_id
    inner join territory_leaf as tl
        on a.territory_id = tl.ancestor_id and c.country_id = tl.country_id
    where
        c.kind <> 'holdback'
        and not exists (
            select 1 from territory_leaf as x
            where x.ancestor_id = any(a.excluded_territories) and x.country_id = c.country_id
        )
    group by l.deal_id, l.line_id, a.acquisition_id, l.fee_pence
),

weighted as (
    select
        deal_id,
        acquisition_id,
        sum(greatest(fee_pence, 1) * cells::numeric / line_cells) as weight
    from (
        select
            *,
            sum(cells) over (partition by line_id) as line_cells
        from source
    ) as s
    group by deal_id, acquisition_id
),

per_deal as (
    select
        deal_id,
        array_agg(acquisition_id order by acquisition_id) as acquisitions,
        array_agg(weight order by acquisition_id) as weights
    from weighted
    group by deal_id
)

select
    r.receipt_id,
    r.received_on,
    s.acquisition_id,
    s.amount_pence
from receipt as r
inner join per_deal as d on r.deal_id = d.deal_id
cross join lateral unnest(
    d.acquisitions, split_pence(r.amount_pence, d.weights)
) as s (acquisition_id, amount_pence);

-- One line a quarter for each acquisition. Payable is worked out on running totals, so rounding
-- never builds up and a refund in a later quarter corrects itself.
create view producer_statement as
with quarterly as (
    select
        acquisition_id,
        date_trunc('quarter', received_on)::date as quarter,
        sum(amount_pence) as received_pence
    from receipt_share
    group by acquisition_id, date_trunc('quarter', received_on)
),

running as (
    select
        q.*,
        a.licensor_id,
        a.advance_pence,
        round(
            sum(q.received_pence) over (
                partition by q.acquisition_id order by q.quarter
            ) * (100 - a.commission_pct) / 100
        )::bigint as producer_to_date
    from quarterly as q
    inner join acquisition as a on q.acquisition_id = a.acquisition_id
),

paid as (
    select
        *,
        greatest(producer_to_date - advance_pence, 0) as payable_to_date
    from running
)

select
    licensor_id,
    acquisition_id,
    quarter,
    received_pence,
    producer_to_date,
    least(producer_to_date, advance_pence) as recouped_to_date,
    payable_to_date - coalesce(lag(payable_to_date) over by_quarter, 0) as payable_pence
from paid
window by_quarter as (partition by acquisition_id order by quarter);
