-- What the events mean: lots, how they were made from each other, and every gram moved.

-- An event that passed validation and changed something.
create table applied_event (
    event_id bigint generated always as identity primary key,
    event_type event_type not null,
    source text not null,
    event_ref text not null,
    site_id integer not null references site,
    occurred_at timestamptz not null,
    received_at timestamptz not null,
    details jsonb not null,
    applied_at timestamptz not null default clock_timestamp(),
    voided_by bigint references applied_event,
    unique (source, event_ref)
);

create index applied_event_occurred_idx on applied_event (occurred_at);
create index applied_event_correction_idx on applied_event (source, (details ->> 'event'))
where event_type = 'correct_input';

create table lot (
    lot_id bigint generated always as identity primary key,
    code text not null unique,
    product_id integer not null references product,
    site_id integer not null references site,
    made_by bigint not null references applied_event,
    made_at timestamptz not null,
    use_by date not null,
    made_g bigint not null check (made_g > 0),
    -- Kept in step with stock_move by record_move(); the check is the last line of defence.
    on_hand_g bigint not null default 0 check (on_hand_g >= 0),
    supplier_id integer references supplier,
    supplier_lot text,
    voided boolean not null default false
);

create index lot_product_idx on lot (product_id, made_at);
create index lot_supplier_idx on lot (supplier_id, supplier_lot) where supplier_id is not null;
create index lot_made_by_idx on lot (made_by);

-- Allergens a particular delivery contains beyond its specification, for example after a
-- supplier admits to cross-contamination.
create table lot_extra_allergen (
    lot_id bigint not null references lot,
    allergen text not null references allergen,
    reported_at timestamptz not null default now(),
    note text not null,
    primary key (lot_id, allergen)
);

create table stock_move (
    move_id bigint generated always as identity primary key,
    event_id bigint not null references applied_event,
    lot_id bigint not null references lot,
    kind move_kind not null,
    qty_g bigint not null check (qty_g <> 0),
    customer_id integer references customer,
    order_ref text,
    reason text,
    check ((kind = 'despatch') = (customer_id is not null))
);

create index stock_move_lot_idx on stock_move (lot_id) include (kind, qty_g);
create index stock_move_event_idx on stock_move (event_id);
create index stock_move_customer_idx on stock_move (customer_id) where kind = 'despatch';

create trigger stock_move_append_only before update or delete on stock_move
for each statement execute function refuse_change();

-- A count is a statement about one moment, so what the books said at that moment is kept too.
create table stock_count (
    event_id bigint primary key references applied_event,
    lot_id bigint not null references lot,
    counted_at timestamptz not null,
    counted_g bigint not null check (counted_g >= 0),
    booked_g bigint not null
);

create index stock_count_lot_idx on stock_count (lot_id, counted_at);

-- "child contains qty_g of parent". A wrongly scanned ingredient is corrected by closing the old
-- row and adding a new one, so the original claim stays visible.
create table lot_edge (
    edge_id bigint generated always as identity primary key,
    parent_id bigint not null references lot,
    child_id bigint not null references lot,
    qty_g bigint not null check (qty_g > 0),
    event_id bigint not null references applied_event,
    removed_by bigint references applied_event,
    check (parent_id <> child_id)
);

create unique index lot_edge_active_idx on lot_edge (parent_id, child_id)
where removed_by is null;
create index lot_edge_child_idx on lot_edge (child_id) where removed_by is null;
create index lot_edge_event_idx on lot_edge (event_id);

-- Every ancestor of every lot, with the number of distinct routes between them.
--
-- The route count is what makes removal possible. A sauce can reach a meal both directly and
-- through rework. Removing one of those links must not forget the other, and with a count the
-- answer is simple subtraction.
create table lot_closure (
    ancestor_id bigint not null references lot,
    descendant_id bigint not null references lot,
    routes bigint not null check (routes > 0),
    primary key (ancestor_id, descendant_id)
);

create index lot_closure_up_idx on lot_closure (descendant_id, ancestor_id);

-- Things that happened but should not have. Events describe the physical world, so a held lot
-- that has left on a lorry must be recorded, loudly, not rejected.
create table alert (
    alert_id bigint generated always as identity primary key,
    event_id bigint not null references applied_event,
    lot_id bigint not null references lot,
    kind text not null check (kind in ('held_lot_used', 'held_lot_despatched', 'past_use_by')),
    raised_at timestamptz not null default now(),
    unique (event_id, lot_id, kind)
);
