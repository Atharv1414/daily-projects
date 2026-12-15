-- What quality, operations and auditors read.

-- Where every gram of a lot went. `unexplained_g` is stock that counts could not find (positive)
-- or found extra (negative).
create view lot_balance as
select
    l.lot_id,
    l.code,
    p.sku,
    p.kind,
    l.made_at,
    l.use_by,
    l.made_g,
    l.on_hand_g,
    coalesce(-sum(m.qty_g) filter (where m.kind = 'consume'), 0)::bigint as used_g,
    coalesce(-sum(m.qty_g) filter (where m.kind = 'despatch'), 0)::bigint as despatched_g,
    coalesce(-sum(m.qty_g) filter (where m.kind = 'dispose'), 0)::bigint as disposed_g,
    coalesce(-sum(m.qty_g) filter (where m.kind = 'adjust'), 0)::bigint as unexplained_g
from lot as l
inner join product as p on l.product_id = p.product_id
left join stock_move as m on l.lot_id = m.lot_id
where not l.voided
group by l.lot_id, p.sku, p.kind;

-- The first page of a recall report. The finished-goods mass balance is what an auditor asks for:
-- of everything made, how much can be accounted for?
create view recall_summary as
select
    rc.case_id,
    rc.title,
    rc.status,
    rc.is_drill,
    count(*) as lots,
    count(*) filter (where b.kind = 'finished') as finished_lots,
    count(*) filter (where not rl.linked) as lots_to_review,
    round(
        sum(b.on_hand_g) filter (where b.kind = 'finished' and rl.released_at is null) / 1000.0, 1
    ) as held_kg,
    round(sum(b.despatched_g) / 1000.0, 1) as despatched_kg,
    (
        select count(distinct c.customer_id)
        from (
            select m.customer_id
            from recall_lot as x
            inner join stock_move as m on x.lot_id = m.lot_id and m.kind = 'despatch'
            where x.case_id = rc.case_id
            group by m.customer_id, m.lot_id
            having sum(m.qty_g) <> 0  -- a voided despatch leaves nothing behind
        ) as c
    ) as customers,
    round(
        100.0 * sum(b.despatched_g + b.on_hand_g + b.disposed_g) filter (where b.kind = 'finished')
        / nullif(sum(b.made_g) filter (where b.kind = 'finished'), 0), 2
    ) as finished_accounted_pct
from recall_case as rc
inner join recall_lot as rl on rc.case_id = rl.case_id
inner join lot_balance as b on rl.lot_id = b.lot_id
group by rc.case_id;

-- Who to call, in order: the most product still inside its use-by date first.
create function recall_call_list(p_case bigint, p_today date default current_date)
returns table (
    call_order bigint, customer text, recall_contact text, orders bigint, lots bigint,
    sent_kg numeric, still_in_date_kg numeric, latest_use_by date
)
language sql
stable
as $$
    with sent as (
        select m.customer_id, m.order_ref, l.lot_id, l.use_by, -sum(m.qty_g) as qty_g
        from recall_lot as rl
        join stock_move as m on m.lot_id = rl.lot_id and m.kind = 'despatch'
        join lot as l on l.lot_id = rl.lot_id
        where rl.case_id = p_case
        group by m.customer_id, m.order_ref, l.lot_id
        -- A voided despatch nets to nothing and must not trigger a phone call.
        having sum(m.qty_g) <> 0
    )

    select
        row_number() over (
            order by sum(s.qty_g) filter (where s.use_by >= p_today) desc nulls last, c.name
        ),
        c.name, c.recall_contact, count(distinct s.order_ref), count(distinct s.lot_id),
        round(sum(s.qty_g) / 1000.0, 1),
        round(coalesce(sum(s.qty_g) filter (where s.use_by >= p_today), 0) / 1000.0, 1),
        max(s.use_by)
    from sent as s
    join customer as c on c.customer_id = s.customer_id
    group by c.customer_id
    order by 1;
$$;

-- Finished lots that contain an allergen their label does not mention, traced through every
-- ingredient. Undeclared allergens are a common reason for food recalls.
create view undeclared_allergen as
with raw_allergen as (
    select
        l.lot_id,
        pa.allergen
    from lot as l
    inner join product as p on l.product_id = p.product_id and p.kind = 'raw'
    inner join product_allergen as pa on l.product_id = pa.product_id
    where not l.voided
    union
    select
        x.lot_id,
        x.allergen
    from lot_extra_allergen as x
)

select
    f.lot_id,
    f.code,
    p.sku,
    ra.allergen,
    f.on_hand_g,
    array_agg(distinct a.code order by a.code) as from_lots
from raw_allergen as ra
inner join lot_closure as c on ra.lot_id = c.ancestor_id
inner join lot as f on c.descendant_id = f.lot_id
inner join product as p on f.product_id = p.product_id and p.kind = 'finished'
inner join lot as a on ra.lot_id = a.lot_id
where
    not exists (
        select 1 from product_allergen as label
        where label.product_id = f.product_id and label.allergen = ra.allergen
    )
group by f.lot_id, p.sku, ra.allergen;

-- Yield of every batch against its own recent history. A batch far from normal usually means a
-- mis-scan, so this finds bad traceability data as well as waste.
create view batch_yield as
with batch as (
    select
        e.event_id,
        e.event_ref,
        e.occurred_at,
        o.product_id,
        o.output_g,
        i.input_g,
        o.output_g::numeric / i.input_g as yield
    from applied_event as e
    inner join lateral (
        select
            min(l.product_id) as product_id,
            sum(l.made_g) as output_g
        from lot as l
        where l.made_by = e.event_id
    ) as o on true
    inner join lateral (
        select -sum(m.qty_g) as input_g
        from stock_move as m
        where m.event_id = e.event_id and m.kind = 'consume'
    ) as i on true
    where e.event_type = 'transform' and e.voided_by is null
),

scored as (
    select
        b.*,
        avg(b.yield) over recent as usual_yield,
        stddev_samp(b.yield) over recent as usual_spread,
        count(*) over recent as history
    from batch as b
    window recent as (
        partition by b.product_id
        order by b.occurred_at, b.event_id
        rows between 30 preceding and 1 preceding
    )
)

select
    s.event_ref,
    s.occurred_at,
    p.sku,
    s.input_g,
    s.output_g,
    p.expected_yield,
    round(s.yield, 4) as yield,
    round((s.yield - s.usual_yield) / nullif(s.usual_spread, 0), 1) as z_score,
    abs(s.yield - p.expected_yield) > p.yield_tolerance as outside_tolerance,
    s.history >= 10
    and abs(s.yield - s.usual_yield) > 4 * s.usual_spread as unusual
from scored as s
inner join product as p on s.product_id = p.product_id;

-- If this ingredient lot turned out to be bad, how big would the recall be? Run before anything
-- goes wrong, it shows where smaller deliveries or cleaner changeovers would pay off.
create view recall_size as
with reach as (
    select
        r.lot_id,
        r.product_id,
        count(distinct f.lot_id) as finished_lots,
        coalesce(sum(b.despatched_g + b.on_hand_g), 0) / 1000.0 as finished_kg,
        count(distinct f.product_id) as products
    from lot as r
    inner join product as p on r.product_id = p.product_id and p.kind = 'raw'
    left join lot_closure as c on r.lot_id = c.ancestor_id
    left join lot as f
        on
            c.descendant_id = f.lot_id
            and exists (
                select 1 from product as fp
                where fp.product_id = f.product_id and fp.kind = 'finished'
            )
    left join lot_balance as b on f.lot_id = b.lot_id
    where not r.voided
    group by r.lot_id
)

select
    p.sku,
    grouping(p.sku) = 1 as is_total,
    count(*) as lots,
    round(percentile_cont(0.5) within group (order by h.finished_lots)::numeric, 0)
        as median_finished_lots,
    max(h.finished_lots) as worst_finished_lots,
    round(percentile_cont(0.5) within group (order by h.finished_kg)::numeric, 0) as median_kg,
    round(max(h.finished_kg), 0) as worst_kg,
    max(h.products) as most_products
from reach as h
inner join product as p on h.product_id = p.product_id
group by rollup (p.sku);

-- Health of the feed, by source and overall.
create view feed_quality as
select
    coalesce(i.source, 'all sources') as feed,
    grouping(i.source) = 1 as is_total,
    count(*) as messages,
    count(*) filter (where i.status = 'applied') as applied,
    count(*) filter (where i.status = 'waiting') as waiting,
    count(*) filter (where i.status = 'quarantined') as quarantined,
    count(*) filter (where i.status = 'cancelled') as cancelled,
    count(*) filter (where i.status = 'applied' and i.attempts > 1) as arrived_early,
    round(100.0 * count(*) filter (where i.status = 'applied') / count(*), 2) as applied_pct,
    (
        select coalesce(sum(k.resends), 0) from event_key as k
        where grouping(i.source) = 1 or k.source = i.source
    ) as resends_ignored
from event_inbox as i
group by rollup (i.source);

-- Books that do not balance. Expected to be empty at all times.
create view integrity_errors as
select
    'stock does not match ledger' as problem,
    l.code as subject
from lot as l
left join stock_move as m on l.lot_id = m.lot_id
group by l.lot_id
having l.on_hand_g <> coalesce(sum(m.qty_g), 0)
union all
select
    'batch made from nothing' as problem,
    l.code as subject
from lot as l
inner join product as p on l.product_id = p.product_id
where
    p.kind <> 'raw' and not l.voided and not exists (
        select 1 from lot_edge as e
        where e.child_id = l.lot_id and e.removed_by is null
    )
union all
select
    'lot missing from an open recall' as problem,
    l.code as subject
from recall_root as r
inner join recall_case as rc on r.case_id = rc.case_id and rc.status = 'open'
inner join lot_closure as c on r.lot_id = c.ancestor_id
inner join lot as l on c.descendant_id = l.lot_id
where not exists (
    select 1 from recall_lot as rl
    where rl.case_id = r.case_id and rl.lot_id = c.descendant_id
);
