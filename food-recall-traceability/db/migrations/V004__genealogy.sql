-- Maintaining and reading the family tree of lots.

-- Locking rule for anything that touches the tree:
--   ordinary events take the lock shared, so many can run at once;
--   corrections, voids and opening a recall take it exclusively, because they rewrite or read
--   relationships that a concurrent event could be extending.
create function lock_genealogy(p_exclusive boolean) returns void
language plpgsql
as $$
begin
    if p_exclusive then
        perform pg_advisory_xact_lock(hashtext('genealogy'));
    else
        perform pg_advisory_xact_lock_shared(hashtext('genealogy'));
    end if;
end;
$$;

-- Adding parent -> child creates (routes into parent) x (routes out of child) new routes between
-- every ancestor of the parent and every descendant of the child.
create function closure_add(p_parent bigint, p_child bigint) returns void
language sql
as $$
    insert into lot_closure (ancestor_id, descendant_id, routes)
    select a.lot_id, d.lot_id, a.routes * d.routes
    from (
        select ancestor_id as lot_id, routes from lot_closure where descendant_id = p_parent
        union all
        select p_parent, 1
    ) as a
    cross join (
        select descendant_id as lot_id, routes from lot_closure where ancestor_id = p_child
        union all
        select p_child, 1
    ) as d
    on conflict (ancestor_id, descendant_id)
    do update set routes = lot_closure.routes + excluded.routes;
$$;

-- The exact reverse. A pair whose last route goes is deleted, any other keeps the remainder; no
-- row is touched by both halves.
create function closure_remove(p_parent bigint, p_child bigint) returns void
language sql
as $$
    with delta as materialized (
        select a.lot_id as ancestor_id, d.lot_id as descendant_id, a.routes * d.routes as routes
        from (
            select ancestor_id as lot_id, routes from lot_closure where descendant_id = p_parent
            union all
            select p_parent, 1
        ) as a
        cross join (
            select descendant_id as lot_id, routes from lot_closure where ancestor_id = p_child
            union all
            select p_child, 1
        ) as d
    ),

    gone as (
        delete from lot_closure as c
        using delta as x
        where c.ancestor_id = x.ancestor_id and c.descendant_id = x.descendant_id
            and c.routes = x.routes
    )

    update lot_closure as c set routes = c.routes - x.routes
    from delta as x
    where c.ancestor_id = x.ancestor_id and c.descendant_id = x.descendant_id
        and c.routes > x.routes;
$$;

create function lot_id_of(p_code text) returns bigint
language plpgsql
stable
as $$
declare
    v_id bigint;
begin
    select lot_id into v_id from lot where code = p_code and not voided;
    if v_id is null then
        perform fail('unknown_lot', format('lot %s is not known', p_code), p_code);
    end if;
    return v_id;
end;
$$;

-- Every lot that contains any of `p_lot`, with how much.
--
-- `share` is the part of the descendant's weight that came from the traced lot: the product of
-- the mixing ratios along a route, summed over routes. It assumes batches are well mixed.
create function trace_forward(p_lot text)
returns table (
    lot_id bigint, code text, sku text, kind product_kind, depth integer,
    share numeric, exposed_g bigint
)
language sql
stable
as $$
    with recursive walk as (
        select lot_id_of(p_lot) as lot_id, 0 as depth, 1::numeric as share
        union all
        select e.child_id, w.depth + 1, w.share * e.qty_g / i.total_g
        from walk as w
        join lot_edge as e on e.parent_id = w.lot_id and e.removed_by is null
        cross join lateral (
            select sum(x.qty_g) as total_g from lot_edge as x
            where x.child_id = e.child_id and x.removed_by is null
        ) as i
    ),

    combined as (
        select w.lot_id, max(w.depth) as depth, sum(w.share) as share
        from walk as w
        group by w.lot_id
    )

    select l.lot_id, l.code, p.sku, p.kind, c.depth, round(c.share, 6),
        round(c.share * l.made_g)::bigint
    from combined as c
    join lot as l on l.lot_id = c.lot_id
    join product as p on p.product_id = l.product_id
    order by c.depth, l.code;
$$;

-- Everything that went into `p_lot`, down to the supplier's own lot number. `share` is the part
-- of p_lot that came from each ancestor.
create function trace_back(p_lot text)
returns table (
    lot_id bigint, code text, sku text, kind product_kind, depth integer,
    share numeric, supplier text, supplier_lot text
)
language sql
stable
as $$
    with recursive walk as (
        select lot_id_of(p_lot) as lot_id, 0 as depth, 1::numeric as share
        union all
        select e.parent_id, w.depth + 1, w.share * e.qty_g / i.total_g
        from walk as w
        join lot_edge as e on e.child_id = w.lot_id and e.removed_by is null
        cross join lateral (
            select sum(x.qty_g) as total_g from lot_edge as x
            where x.child_id = w.lot_id and x.removed_by is null
        ) as i
    ),

    combined as (
        select w.lot_id, max(w.depth) as depth, sum(w.share) as share
        from walk as w
        group by w.lot_id
    )

    select l.lot_id, l.code, p.sku, p.kind, c.depth, round(c.share, 6), s.name, l.supplier_lot
    from combined as c
    join lot as l on l.lot_id = c.lot_id
    join product as p on p.product_id = l.product_id
    left join supplier as s on s.supplier_id = l.supplier_id
    order by c.depth, l.code;
$$;

-- Rebuilds the closure from the edges and reports differences: expected to return no rows.
create function closure_errors()
returns table (ancestor_id bigint, descendant_id bigint, stored bigint, actual bigint)
language sql
stable
as $$
    with recursive route as (
        select e.parent_id as ancestor_id, e.child_id as descendant_id
        from lot_edge as e
        where e.removed_by is null
        union all
        select r.ancestor_id, e.child_id
        from route as r
        join lot_edge as e on e.parent_id = r.descendant_id and e.removed_by is null
    ),

    counted as (
        select r.ancestor_id, r.descendant_id, count(*) as routes
        from route as r
        group by r.ancestor_id, r.descendant_id
    )

    select coalesce(c.ancestor_id, n.ancestor_id), coalesce(c.descendant_id, n.descendant_id),
        c.routes, n.routes
    from lot_closure as c
    full join counted as n
        on n.ancestor_id = c.ancestor_id and n.descendant_id = c.descendant_id
    where c.routes is distinct from n.routes;
$$;
