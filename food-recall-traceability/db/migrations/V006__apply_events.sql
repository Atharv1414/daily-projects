-- Turning a message into facts. Each apply_* function either succeeds completely or raises one
-- of the FT codes, in which case process_inbox() rolls that event back and files it.

create function json_text(p_json jsonb, p_key text) returns text
language plpgsql
stable
as $$
begin
    if jsonb_typeof(p_json -> p_key) is distinct from 'string' or trim(p_json ->> p_key) = '' then
        perform fail('malformed', format('"%s" must be text', p_key));
    end if;
    return trim(p_json ->> p_key);
end;
$$;

create function json_grams(p_json jsonb, p_key text, p_allow_zero boolean default false)
returns bigint
language plpgsql
stable
as $$
declare
    v_value numeric;
begin
    if jsonb_typeof(p_json -> p_key) is distinct from 'number' then
        perform fail('malformed', format('"%s" must be a number', p_key));
    end if;
    v_value := (p_json ->> p_key)::numeric;
    if v_value <> trunc(v_value) or v_value < 0 or v_value > 1e12
        or (v_value = 0 and not p_allow_zero) then
        perform fail('malformed', format('"%s" must be a positive whole number of grams', p_key));
    end if;
    return v_value::bigint;
end;
$$;

create function json_lines(p_json jsonb, p_key text) returns setof jsonb
language plpgsql
stable
as $$
begin
    if jsonb_typeof(p_json -> p_key) is distinct from 'array'
        or jsonb_array_length(p_json -> p_key) = 0 then
        perform fail('malformed', format('"%s" must be a non-empty list', p_key));
    end if;
    return query select x.line from jsonb_array_elements(p_json -> p_key) as x (line);
end;
$$;

-- The only way stock changes: a ledger row and the running balance, together.
--
-- Messages arrive late. If stock was counted after this movement happened but before we heard of
-- it, the count already reflects it: the goods were gone when someone looked. Booking it again
-- would take them out twice, so an equal and opposite adjustment goes in with it. The ledger then
-- shows where the goods went, and the counted quantity stands.
create function record_move(
    p_event bigint, p_lot_id bigint, p_kind move_kind, p_qty_g bigint,
    p_happened_at timestamptz, p_customer integer default null, p_order text default null,
    p_reason text default null
) returns void
language plpgsql
as $$
declare
    v_lot lot;
begin
    select * into strict v_lot from lot where lot_id = p_lot_id for no key update;
    if exists (
        select 1 from stock_count where lot_id = p_lot_id and counted_at > p_happened_at
    ) then
        insert into stock_move (event_id, lot_id, kind, qty_g, customer_id, order_ref, reason)
        values
        (p_event, p_lot_id, p_kind, p_qty_g, p_customer, p_order, p_reason),
        (p_event, p_lot_id, 'adjust', -p_qty_g, null, null, 'already counted');
        return;
    end if;
    if v_lot.on_hand_g + p_qty_g < 0 then
        perform fail(
            'insufficient_stock',
            format('lot %s has %s g, %s g needed', v_lot.code, v_lot.on_hand_g, -p_qty_g),
            v_lot.code
        );
    end if;
    insert into stock_move (event_id, lot_id, kind, qty_g, customer_id, order_ref, reason)
    values (p_event, p_lot_id, p_kind, p_qty_g, p_customer, p_order, p_reason);
    update lot set on_hand_g = on_hand_g + p_qty_g where lot_id = p_lot_id;
end;
$$;

create function make_lot(
    p_event applied_event, p_json jsonb, p_kinds product_kind [], p_move move_kind,
    p_supplier integer default null, p_supplier_lot text default null
) returns bigint
language plpgsql
as $$
declare
    v_code text := json_text(p_json, 'lot');
    v_product product;
    v_lot_id bigint;
    v_qty bigint := json_grams(p_json, 'qty_g');
begin
    select * into v_product from product where sku = json_text(p_json, 'product');
    if v_product.product_id is null then
        perform fail('unknown_reference', format('no product %s', p_json ->> 'product'));
    end if;
    if v_product.kind <> all(p_kinds) then
        perform fail(
            'wrong_product_kind', format('%s is a %s product', v_product.sku, v_product.kind)
        );
    end if;
    insert into lot (
        code, product_id, site_id, made_by, made_at, use_by, made_g, supplier_id, supplier_lot
    ) values (
        v_code, v_product.product_id, p_event.site_id, p_event.event_id, p_event.occurred_at,
        (p_event.occurred_at at time zone 'Europe/London')::date + v_product.shelf_life_days,
        v_qty, p_supplier, p_supplier_lot
    )
    on conflict (code) do nothing
    returning lot_id into v_lot_id;
    if v_lot_id is null then
        perform fail('lot_already_exists', format('lot %s already exists', v_code));
    end if;
    perform record_move(p_event.event_id, v_lot_id, p_move, v_qty, p_event.occurred_at);
    return v_lot_id;
end;
$$;

create function raise_alerts(p_event applied_event, p_lot_id bigint, p_held_kind text) returns void
language sql
as $$
    insert into alert (event_id, lot_id, kind)
    select p_event.event_id, p_lot_id, p_held_kind
    where is_held(p_lot_id)
    union all
    select p_event.event_id, p_lot_id, 'past_use_by'
    from lot as l
    where l.lot_id = p_lot_id
        and l.use_by < (p_event.occurred_at at time zone 'Europe/London')::date
    on conflict do nothing;
$$;

create function apply_receive(p_event applied_event) returns void
language plpgsql
as $$
declare
    v_supplier integer;
begin
    select supplier_id into v_supplier from supplier
    where code = json_text(p_event.details, 'supplier');
    if v_supplier is null then
        perform fail(
            'unknown_reference', format('no supplier %s', p_event.details ->> 'supplier')
        );
    end if;
    perform make_lot(
        p_event, p_event.details, '{raw}', 'receive', v_supplier,
        json_text(p_event.details, 'supplier_lot')
    );
end;
$$;

-- Several inputs become one or more outputs. With more than one output (a main product and
-- trimmings for rework, say) each input is shared between them by weight.
create function apply_transform(p_event applied_event) returns void
language plpgsql
as $$
declare
    v_input record;
    v_line jsonb;
    v_outputs bigint [] := '{}';
    v_parents bigint [] := '{}';
    v_output_total numeric;
begin
    -- Inputs are locked in id order so that two transforms sharing lots cannot deadlock. The same
    -- lot scanned twice is one input.
    for v_input in
        select lot_id_of(json_text(x.line, 'lot')) as lot_id,
            sum(json_grams(x.line, 'qty_g'))::bigint as qty_g
        from json_lines(p_event.details, 'inputs') as x (line)
        group by 1
        order by 1
    loop
        perform record_move(
            p_event.event_id, v_input.lot_id, 'consume', -v_input.qty_g, p_event.occurred_at
        );
        perform raise_alerts(p_event, v_input.lot_id, 'held_lot_used');
        v_parents := v_parents || v_input.lot_id;
    end loop;

    for v_line in select x.line from json_lines(p_event.details, 'outputs') as x (line) loop
        v_outputs := v_outputs
            || make_lot(p_event, v_line, '{intermediate,finished}', 'produce');
    end loop;

    select sum(made_g) into v_output_total from lot where lot_id = any(v_outputs);
    insert into lot_edge (parent_id, child_id, qty_g, event_id)
    select m.lot_id, o.lot_id, greatest(1, round(-m.qty_g * o.made_g / v_output_total)),
        p_event.event_id
    from stock_move as m
    cross join lot as o
    where m.event_id = p_event.event_id and m.kind = 'consume' and o.lot_id = any(v_outputs);

    perform closure_add(e.parent_id, e.child_id) from lot_edge as e
    where e.event_id = p_event.event_id;
    perform refresh_open_recalls(v_parents);
end;
$$;

create function apply_despatch(p_event applied_event) returns void
language plpgsql
as $$
declare
    v_customer integer;
    v_line record;
begin
    select customer_id into v_customer from customer
    where code = json_text(p_event.details, 'customer');
    if v_customer is null then
        perform fail(
            'unknown_reference', format('no customer %s', p_event.details ->> 'customer')
        );
    end if;
    for v_line in
        select lot_id_of(json_text(x.line, 'lot')) as lot_id,
            sum(json_grams(x.line, 'qty_g'))::bigint as qty_g
        from json_lines(p_event.details, 'lines') as x (line)
        group by 1
        order by 1
    loop
        if (
            select p.kind from lot as l join product as p on p.product_id = l.product_id
            where l.lot_id = v_line.lot_id
        ) <> 'finished' then
            perform fail('wrong_product_kind', 'only finished goods are sent to customers');
        end if;
        perform record_move(
            p_event.event_id, v_line.lot_id, 'despatch', -v_line.qty_g, p_event.occurred_at,
            v_customer, json_text(p_event.details, 'order')
        );
        perform raise_alerts(p_event, v_line.lot_id, 'held_lot_despatched');
    end loop;
end;
$$;

create function apply_dispose(p_event applied_event) returns void
language plpgsql
as $$
declare
    -- Checked before the lot is looked up: a bad quantity will not get better by waiting.
    v_qty bigint := json_grams(p_event.details, 'qty_g');
begin
    perform record_move(
        p_event.event_id, lot_id_of(json_text(p_event.details, 'lot')), 'dispose', -v_qty, p_event.occurred_at, null, null,
        json_text(p_event.details, 'reason')
    );
end;
$$;

-- A stock count says what was there at one moment, so it is compared with what the books say for
-- that moment, leaving out anything that happened since.
create function apply_count(p_event applied_event) returns void
language plpgsql
as $$
declare
    v_lot_id bigint := lot_id_of(json_text(p_event.details, 'lot'));
    v_counted bigint := json_grams(p_event.details, 'counted_g', true);
    v_booked bigint;
begin
    perform 1 from lot where lot_id = v_lot_id for no key update;
    select coalesce(sum(m.qty_g), 0) into v_booked
    from stock_move as m
    join applied_event as e on e.event_id = m.event_id
    where m.lot_id = v_lot_id and e.occurred_at <= p_event.occurred_at;
    -- The move is booked before the count is filed, or the count would cancel its own correction.
    if v_counted <> v_booked then
        perform record_move(
            p_event.event_id, v_lot_id, 'adjust', v_counted - v_booked, p_event.occurred_at,
            null, null, 'stock count'
        );
    end if;
    insert into stock_count (event_id, lot_id, counted_at, counted_g, booked_g)
    values (p_event.event_id, v_lot_id, p_event.occurred_at, v_counted, v_booked);
end;
$$;

create function find_target(p_event applied_event) returns applied_event
language plpgsql
as $$
declare
    v_target applied_event;
begin
    select * into v_target from applied_event
    where source = p_event.source and event_ref = json_text(p_event.details, 'event')
    for no key update;
    if v_target.event_id is null then
        perform fail(
            'unknown_event', format('event %s has not been applied', p_event.details ->> 'event'),
            p_event.source || '/' || (p_event.details ->> 'event')
        );
    elsif v_target.voided_by is not null then
        perform fail(
            'cannot_correct', format('event %s is already void', p_event.details ->> 'event')
        );
    end if;
    return v_target;
end;
$$;

-- Undoes an event by adding its opposite. Refused once something else depends on it: the later
-- events have to be voided first, newest to oldest.
create function apply_void(p_event applied_event) returns void
language plpgsql
as $$
declare
    v_target applied_event;
    v_move record;
    v_edge record;
begin
    -- A load keyed twice often has no stock left for the second copy, so that copy is still
    -- waiting when its cancellation arrives. Cancelling it there is all that is needed.
    update event_inbox
    set status = 'cancelled', waiting_for = null,
        error_message = format('cancelled by %s before it was applied', p_event.event_ref)
    where source = p_event.source and event_ref = json_text(p_event.details, 'event')
        and status = 'waiting';
    if found then
        return;
    end if;
    v_target := find_target(p_event);
    if v_target.event_type in ('void', 'correct_input', 'count') then
        perform fail('cannot_correct', format(
            'a %s cannot be voided: send a new one', v_target.event_type
        ));
    end if;
    if exists (
        select 1 from lot as l join stock_move as m on m.lot_id = l.lot_id
        where l.made_by = v_target.event_id and m.event_id <> v_target.event_id
    ) then
        perform fail('lot_in_use', 'a lot this event made has already been used or moved');
    end if;
    for v_edge in
        update lot_edge set removed_by = p_event.event_id
        where child_id in (select lot_id from lot where made_by = v_target.event_id)
            and removed_by is null
        returning parent_id, child_id
    loop
        perform closure_remove(v_edge.parent_id, v_edge.child_id);
    end loop;
    -- Net of any corrections: if the batch was corrected from lot A to lot B, voiding it must
    -- give the stock back to B.
    for v_move in
        select m.lot_id, m.kind, sum(m.qty_g)::bigint as qty_g, m.customer_id, m.order_ref
        from stock_move as m
        join applied_event as e on e.event_id = m.event_id
        where m.kind <> 'adjust' and (
            m.event_id = v_target.event_id or (
                e.event_type = 'correct_input' and e.source = v_target.source
                and e.details ->> 'event' = v_target.event_ref
            )
        )
        group by m.lot_id, m.kind, m.customer_id, m.order_ref
        having sum(m.qty_g) <> 0
        order by m.lot_id
    loop
        perform record_move(
            p_event.event_id, v_move.lot_id, v_move.kind, -v_move.qty_g, v_target.occurred_at,
            v_move.customer_id, v_move.order_ref, 'void'
        );
    end loop;
    update lot set voided = true where made_by = v_target.event_id;
    update applied_event set voided_by = p_event.event_id where event_id = v_target.event_id;
end;
$$;

-- "That batch did not use lot A, it used lot B." Allowed even when the batch has since been used
-- in other things, which is exactly when getting it right matters.
create function apply_correct_input(p_event applied_event) returns void
language plpgsql
as $$
declare
    v_target applied_event := find_target(p_event);
    v_wrong bigint := lot_id_of(json_text(p_event.details, 'wrong_lot'));
    v_right bigint := lot_id_of(json_text(p_event.details, 'right_lot'));
    v_qty bigint;
    v_edge record;
    v_existing bigint;
begin
    if v_wrong = v_right then
        perform fail('malformed', 'the wrong lot and the right lot are the same');
    end if;
    select sum(m.qty_g) into v_qty from stock_move as m
    join applied_event as e on e.event_id = m.event_id
    where m.lot_id = v_wrong and m.kind = 'consume' and (
        e.event_id = v_target.event_id
        or (
            e.event_type = 'correct_input' and e.source = v_target.source
            and e.details ->> 'event' = v_target.event_ref
        )
    );
    if v_target.event_type <> 'transform' or coalesce(v_qty, 0) = 0 then
        perform fail(
            'cannot_correct',
            format('event %s did not use lot %s', v_target.event_ref, p_event.details ->> 'wrong_lot')
        );
    end if;
    if exists (
        select 1 from lot as o
        left join lot_closure as c on c.ancestor_id = o.lot_id and c.descendant_id = v_right
        where o.made_by = v_target.event_id and (o.lot_id = v_right or c.ancestor_id is not null)
    ) then
        perform fail('would_create_cycle', 'the right lot was itself made from this batch');
    end if;

    -- Ledger: give the wrong lot back and take the right one, as of when the batch was made.
    -- Rows are locked in id order first so that this cannot deadlock with a transform.
    perform 1 from lot where lot_id in (v_wrong, v_right) order by lot_id for no key update;
    perform record_move(
        p_event.event_id, v_wrong, 'consume', -v_qty, v_target.occurred_at, null, null, 'correction'
    );
    perform record_move(
        p_event.event_id, v_right, 'consume', v_qty, v_target.occurred_at, null, null, 'correction'
    );

    for v_edge in
        update lot_edge set removed_by = p_event.event_id
        where parent_id = v_wrong and removed_by is null
            and child_id in (select lot_id from lot where made_by = v_target.event_id)
        returning child_id, qty_g
    loop
        perform closure_remove(v_wrong, v_edge.child_id);
        -- The right lot may already be an input. Then the two rows become one.
        v_existing := null;
        update lot_edge set removed_by = p_event.event_id
        where parent_id = v_right and child_id = v_edge.child_id and removed_by is null
        returning qty_g into v_existing;
        insert into lot_edge (parent_id, child_id, qty_g, event_id)
        values (
            v_right, v_edge.child_id, v_edge.qty_g + coalesce(v_existing, 0), p_event.event_id
        );
        if v_existing is null then
            perform closure_add(v_right, v_edge.child_id);
        end if;
    end loop;
    perform raise_alerts(p_event, v_right, 'held_lot_used');
    perform refresh_open_recalls(array[v_wrong, v_right]);
end;
$$;
