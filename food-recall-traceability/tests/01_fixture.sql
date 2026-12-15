-- Helpers for the behaviour tests. Events are sent through the real front door and processed, all
-- inside the test's own rolled-back transaction. Test lots are named T-... to stay clear of the
-- seeded factory.
create function pg_temp.send(
    p_ref text, p_payload jsonb, p_at text default '2027-01-10T08:00:00Z',
    p_received timestamptz default null
) returns text
language plpgsql
as $$
declare
    v_result text;
begin
    v_result := submit_event(
        'test', p_ref, jsonb_build_object('site', 'LDS', 'at', p_at) || p_payload,
        coalesce(p_received, p_at::timestamptz + interval '5 seconds')
    );
    if v_result <> 'accepted' then
        return v_result;
    end if;
    while process_inbox() > 0 loop
        null;
    end loop;
    return (
        select concat_ws(':', status, error_name) from event_inbox
        where source = 'test' and event_ref = p_ref
        order by inbox_id desc limit 1
    );
end;
$$;

create function pg_temp.status_of(p_ref text) returns text
language sql
as $$
    select concat_ws(':', status, error_name) from event_inbox
    where source = 'test' and event_ref = p_ref
    order by inbox_id desc limit 1;
$$;

create function pg_temp.receive(
    p_ref text, p_lot text, p_sku text, p_kg integer, p_at text
    default '2027-01-10T06:00:00Z'
) returns text
language sql
as $$
    select pg_temp.send(p_ref, jsonb_build_object(
        'type', 'receive', 'lot', p_lot, 'product', p_sku, 'qty_g', p_kg * 1000,
        'supplier', 'HARV', 'supplier_lot', 'S/' || p_lot
    ), p_at);
$$;

-- pg_temp.make('E1', '{"T-A": 10, "T-B": 5}', 'T-SAUCE', 'SAUCE-TOM', 14): quantities in kg.
create function pg_temp.make(
    p_ref text, p_inputs jsonb, p_lot text, p_sku text, p_kg integer,
    p_at text default '2027-01-10T08:00:00Z'
) returns text
language sql
as $$
    select pg_temp.send(p_ref, jsonb_build_object(
        'type', 'transform',
        'inputs', (
            select jsonb_agg(jsonb_build_object('lot', i.key, 'qty_g', i.value::integer * 1000))
            from jsonb_each_text(p_inputs) as i
        ),
        'outputs', jsonb_build_array(
            jsonb_build_object('lot', p_lot, 'product', p_sku, 'qty_g', p_kg * 1000)
        )
    ), p_at);
$$;

create function pg_temp.sell(
    p_ref text, p_lot text, p_kg integer, p_customer text default 'FRES',
    p_at text default '2027-01-10T12:00:00Z'
) returns text
language sql
as $$
    select pg_temp.send(p_ref, jsonb_build_object(
        'type', 'despatch', 'customer', p_customer, 'order', 'SO-' || p_ref,
        'lines', jsonb_build_array(jsonb_build_object('lot', p_lot, 'qty_g', p_kg * 1000))
    ), p_at);
$$;

create function pg_temp.kg(p_lot text) returns numeric
language sql
as $$
    select trim_scale(on_hand_g / 1000.0) from lot where code = p_lot;
$$;

create function pg_temp.routes(p_from text, p_to text) returns bigint
language sql
as $$
    select c.routes from lot_closure as c
    join lot as a on a.lot_id = c.ancestor_id and a.code = p_from
    join lot as d on d.lot_id = c.descendant_id and d.code = p_to;
$$;

create function pg_temp.event_no(p_ref text) returns bigint
language sql
as $$
    select event_id from applied_event where source = 'test' and event_ref = p_ref;
$$;

-- Recall case numbers by a short name.
create temporary table recall_ids (which text primary key, id bigint);

create function pg_temp.case_no(p_which text) returns bigint
language sql
as $$
    select id from recall_ids where which = p_which;
$$;
