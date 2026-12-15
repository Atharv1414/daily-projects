-- Synthetic factory: Oakbarrow Kitchens, its products, and p_days of scanner traffic with the
-- usual problems. Everything goes through submit_event(), like real messages. Random choices come
-- from hashing names, so every run and every machine produces the same factory.

insert into site (code, name) values ('LDS', 'Leeds kitchen');

insert into supplier (code, name) values
('PENN', 'Pennine Poultry'), ('DALE', 'Dalebrook Dairy'), ('MILL', 'Calder Flour Mills'),
('HARV', 'Harvest Dry Goods'), ('VEGE', 'Vale Vegetables'), ('COAS', 'Coastline Seafood');

insert into customer (code, name, recall_contact) values
('FRES', 'Freshway Stores', 'technical@freshway.example'),
('CORN', 'Corner & Co', 'quality@cornerco.example'),
('MERI', 'Meridian Foodhalls', 'recalls@meridian.example'),
('CAMP', 'Campus Catering', 'ops@campuscatering.example'),
('WARD', 'Wardline Hospitals Supply', 'safety@wardline.example'),
('SNAC', 'Snackbox Vending', 'stock@snackbox.example');

insert into product (sku, name, kind, shelf_life_days, expected_yield) values
('CHICKEN', 'Chicken thigh', 'raw', 9, null),
('BEEF', 'Beef mince', 'raw', 9, null),
('PRAWN', 'Cooked prawns', 'raw', 12, null),
('MILK', 'Whole milk', 'raw', 10, null),
('CHEDDAR', 'Mature cheddar', 'raw', 60, null),
('BUTTER', 'Butter', 'raw', 60, null),
('FLOUR', 'Wheat flour', 'raw', 180, null),
('PASTA', 'Dried egg pasta', 'raw', 365, null),
('RICE', 'Basmati rice', 'raw', 365, null),
('TOMATO', 'Chopped tomatoes', 'raw', 365, null),
('ONION', 'Diced onion', 'raw', 8, null),
('ONIONPWD', 'Onion powder', 'raw', 365, null),
('POTATO', 'Peeled potato', 'raw', 8, null),
('SPICE', 'Tikka spice blend', 'raw', 365, null),
('SOY', 'Soy sauce', 'raw', 365, null),
('VEG', 'Stir-fry vegetables', 'raw', 7, null),
('SAUCE-TOM', 'Tomato base sauce', 'intermediate', 8, 0.9200),
('SAUCE-REWORK', 'Tomato sauce for rework', 'intermediate', 5, 0.9200),
('SAUCE-CHEESE', 'Cheese sauce', 'intermediate', 6, 0.9500),
('SAUCE-TIKKA', 'Tikka sauce', 'intermediate', 8, 0.9300),
('MASH', 'Mashed potato', 'intermediate', 5, 0.9600),
('MEAL-TIKKA', 'Chicken tikka and rice', 'finished', 10, 0.9600),
('MEAL-LASAGNE', 'Beef lasagne', 'finished', 10, 0.9500),
('MEAL-COTTAGE', 'Cottage pie', 'finished', 9, 0.9600),
('MEAL-MAC', 'Macaroni cheese', 'finished', 9, 0.9700),
('MEAL-PRAWN', 'Prawn stir-fry', 'finished', 8, 0.9500);

insert into product_allergen (product_id, allergen)
select
    p.product_id,
    x.allergen
from (
    values
    ('PRAWN', 'crustaceans'), ('MILK', 'milk'), ('CHEDDAR', 'milk'), ('BUTTER', 'milk'),
    ('FLOUR', 'gluten'), ('PASTA', 'gluten'), ('PASTA', 'egg'), ('SPICE', 'mustard'),
    ('SOY', 'soya'), ('SOY', 'gluten'),
    ('MEAL-TIKKA', 'milk'), ('MEAL-TIKKA', 'mustard'),
    ('MEAL-LASAGNE', 'milk'), ('MEAL-LASAGNE', 'gluten'), ('MEAL-LASAGNE', 'egg'),
    ('MEAL-COTTAGE', 'milk'), ('MEAL-MAC', 'milk'), ('MEAL-MAC', 'gluten'), ('MEAL-MAC', 'egg'),
    ('MEAL-PRAWN', 'crustaceans'), ('MEAL-PRAWN', 'soya'), ('MEAL-PRAWN', 'gluten')
) as x (sku, allergen)
inner join product as p on x.sku = p.sku;

insert into recipe_line (product_id, input_product_id, grams_per_kg)
select
    p.product_id,
    i.product_id as input_product_id,
    x.grams
from (
    values
    ('SAUCE-TOM', 'TOMATO', 800), ('SAUCE-TOM', 'ONION', 170), ('SAUCE-TOM', 'ONIONPWD', 30),
    ('SAUCE-CHEESE', 'MILK', 700), ('SAUCE-CHEESE', 'CHEDDAR', 180),
    ('SAUCE-CHEESE', 'BUTTER', 60), ('SAUCE-CHEESE', 'FLOUR', 60),
    ('SAUCE-TIKKA', 'SAUCE-TOM', 600), ('SAUCE-TIKKA', 'MILK', 320), ('SAUCE-TIKKA', 'SPICE', 80),
    ('MASH', 'POTATO', 880), ('MASH', 'MILK', 80), ('MASH', 'BUTTER', 40),
    ('MEAL-TIKKA', 'CHICKEN', 350), ('MEAL-TIKKA', 'SAUCE-TIKKA', 350), ('MEAL-TIKKA', 'RICE', 300),
    ('MEAL-LASAGNE', 'BEEF', 300), ('MEAL-LASAGNE', 'SAUCE-TOM', 300),
    ('MEAL-LASAGNE', 'SAUCE-CHEESE', 220), ('MEAL-LASAGNE', 'PASTA', 180),
    ('MEAL-COTTAGE', 'BEEF', 330),
    ('MEAL-COTTAGE', 'SAUCE-TOM', 170),
    ('MEAL-COTTAGE', 'MASH', 500),
    ('MEAL-MAC', 'PASTA', 420), ('MEAL-MAC', 'SAUCE-CHEESE', 580),
    ('MEAL-PRAWN', 'PRAWN', 300), ('MEAL-PRAWN', 'VEG', 520), ('MEAL-PRAWN', 'SOY', 60),
    ('MEAL-PRAWN', 'RICE', 120)
) as x (sku, input_sku, grams)
inner join product as p on x.sku = p.sku
inner join product as i on x.input_sku = i.sku;

-- How much arrives or is cooked at a time, and from whom.
create table seed_batch (sku text primary key, batch_g bigint not null, supplier text);

insert into seed_batch (sku, batch_g, supplier) values
('CHICKEN', 1500000, 'PENN'), ('BEEF', 1500000, 'PENN'), ('PRAWN', 600000, 'COAS'),
('MILK', 2000000, 'DALE'), ('CHEDDAR', 900000, 'DALE'), ('BUTTER', 500000, 'DALE'),
('FLOUR', 800000, 'MILL'), ('PASTA', 3000000, 'MILL'), ('RICE', 3000000, 'HARV'),
('TOMATO', 4000000, 'HARV'), ('ONION', 500000, 'VEGE'), ('ONIONPWD', 250000, 'HARV'),
('POTATO', 1200000, 'VEGE'), ('SPICE', 300000, 'HARV'), ('SOY', 400000, 'HARV'),
('VEG', 900000, 'VEGE'), ('SAUCE-TOM', 600000, null), ('SAUCE-CHEESE', 500000, null),
('SAUCE-TIKKA', 450000, null), ('MASH', 500000, null), ('MEAL-TIKKA', 420000, null),
('MEAL-LASAGNE', 400000, null), ('MEAL-COTTAGE', 400000, null), ('MEAL-MAC', 350000, null),
('MEAL-PRAWN', 300000, null);

create table seed_stock (
    code text primary key,
    sku text not null,
    seq bigint generated always as identity,
    made_on date not null,
    use_by date not null,
    qty_g bigint not null
);
create index seed_stock_sku_idx on seed_stock (sku, seq) where qty_g > 0;

create table seed_event (
    seq bigint generated always as identity primary key,
    at timestamptz not null,
    source text not null,
    ref text not null,
    payload jsonb not null,
    received_at timestamptz not null
);

create function seed_rand(p_key text) returns double precision
language sql
immutable
as $$
    select ('x' || substr(md5(p_key), 1, 8))::bit(32)::bigint / 4294967296.0;
$$;

create function seed_emit(p_source text, p_at timestamptz, p_payload jsonb) returns text
language plpgsql
as $$
declare
    v_ref text := format(
        '%s-%s', upper(left(p_source, 2)), lpad((select count(*) + 1 from seed_event)::text, 7, '0')
    );
    v_lag double precision := 20 * seed_rand(v_ref || 'lag');
begin
    -- One scanner in twenty-five is out of wifi range and uploads up to six hours later.
    if seed_rand(v_ref || 'late') < 0.04 then
        v_lag := v_lag + 21600 * seed_rand(v_ref || 'how late');
    end if;
    insert into seed_event (at, source, ref, payload, received_at)
    values (
        p_at, p_source, v_ref,
        jsonb_build_object('site', 'LDS', 'at', to_char(p_at at time zone 'UTC',
            'YYYY-MM-DD"T"HH24:MI:SS"Z"')) || p_payload,
        p_at + make_interval(secs => v_lag)
    );
    return v_ref;
end;
$$;

-- Makes one batch of `p_sku`, first making or ordering whatever is missing.
create function seed_make(p_sku text, p_at timestamptz) returns void
language plpgsql
as $$
declare
    v_batch seed_batch;
    v_product product;
    v_day date := (p_at at time zone 'Europe/London')::date;
    v_code text;
    v_key text;
    v_output bigint;
    v_rework bigint := 0;
    v_inputs jsonb := '[]';
    v_outputs jsonb;
    v_line record;
    v_lot record;
    v_need bigint;
    v_take bigint;
    v_decoy text;
    v_true text;
    v_ref text;
begin
    select * into v_batch from seed_batch where sku = p_sku;
    select * into v_product from product where sku = p_sku;
    v_code := format('%s-%s-%s', p_sku, to_char(v_day, 'YYMMDD'), (
        select count(*) + 1 from seed_stock where sku = p_sku and made_on = v_day
    ));
    v_key := v_code;

    if v_product.kind = 'raw' then
        v_output := round(v_batch.batch_g * (0.85 + 0.3 * seed_rand(v_key)));
        perform seed_emit('goods-in', p_at, jsonb_build_object(
            'type', 'receive', 'lot', v_code, 'product', p_sku, 'qty_g', v_output,
            'supplier', v_batch.supplier,
            'supplier_lot', v_batch.supplier || '/' || substr(md5(v_key), 1, 6)
        ));
    else
        v_output := round(
            v_batch.batch_g * v_product.expected_yield * (0.985 + 0.03 * seed_rand(v_key))
        );
        for v_line in
            select i.sku, i.kind, r.grams_per_kg * v_batch.batch_g / 1000 as qty_g
            from recipe_line as r
            join product as i on i.product_id = r.input_product_id
            where r.product_id = v_product.product_id
            order by i.sku
        loop
            v_need := v_line.qty_g;
            while (
                select coalesce(sum(qty_g), 0) from seed_stock
                where sku = v_line.sku and use_by >= v_day
            ) < v_need * case when v_line.kind = 'raw' then 3 else 1 end loop
                perform seed_make(v_line.sku, p_at - case
                    when v_line.kind = 'raw' then interval '4 hours' else interval '90 minutes' end);
            end loop;
            for v_lot in
                select * from seed_stock where sku = v_line.sku and qty_g > 0 and use_by >= v_day
                order by seq
            loop
                exit when v_need = 0;
                v_take := least(v_need, v_lot.qty_g);
                v_inputs := v_inputs || jsonb_build_object('lot', v_lot.code, 'qty_g', v_take);
                update seed_stock set qty_g = qty_g - v_take where code = v_lot.code;
                v_need := v_need - v_take;
                -- Sometimes the scanner is pointed at the pallet next to the right one.
                if v_decoy is null and v_take = v_line.qty_g
                    and seed_rand(v_key || v_lot.code) < 0.03 then
                    select code into v_decoy from seed_stock
                    where sku = v_line.sku and code <> v_lot.code and qty_g > v_take * 2
                    order by seq limit 1;
                    if v_decoy is not null then
                        v_true := v_lot.code;
                        v_inputs := jsonb_set(
                            v_inputs, array[(jsonb_array_length(v_inputs) - 1)::text, 'lot'],
                            to_jsonb(v_decoy)
                        );
                    end if;
                end if;
            end loop;
        end loop;

        -- Leftover tomato sauce goes into tomorrow's first batch, except over the weekend, when
        -- the kettles are cleaned and the chain is broken on purpose.
        if p_sku = 'SAUCE-TOM' and extract(isodow from v_day) <> 1 then
            for v_lot in
                select * from seed_stock
                where sku = 'SAUCE-REWORK' and qty_g > 0 and made_on = v_day - 1
            loop
                v_inputs := v_inputs
                    || jsonb_build_object('lot', v_lot.code, 'qty_g', v_lot.qty_g);
                v_output := v_output + v_lot.qty_g;
                update seed_stock set qty_g = 0 where code = v_lot.code;
            end loop;
        end if;
        v_outputs := jsonb_build_array(
            jsonb_build_object('lot', v_code, 'product', p_sku, 'qty_g', v_output)
        );
        if p_sku = 'SAUCE-TOM' and v_code like '%-1' then
            v_rework := round(v_output * 0.03);
            v_output := v_output - v_rework;
            v_outputs := jsonb_build_array(
                jsonb_build_object('lot', v_code, 'product', p_sku, 'qty_g', v_output),
                jsonb_build_object(
                    'lot', replace(v_code, 'SAUCE-TOM', 'SAUCE-REWORK'),
                    'product', 'SAUCE-REWORK', 'qty_g', v_rework
                )
            );
            insert into seed_stock (code, sku, made_on, use_by, qty_g) values (
                replace(v_code, 'SAUCE-TOM', 'SAUCE-REWORK'), 'SAUCE-REWORK', v_day, v_day + 5,
                v_rework
            );
        end if;
        v_ref := seed_emit(
            case v_product.kind when 'finished' then 'packing' else 'kitchen' end, p_at,
            jsonb_build_object('type', 'transform', 'inputs', v_inputs, 'outputs', v_outputs)
        );
        if v_decoy is not null then
            perform seed_emit(
                case v_product.kind when 'finished' then 'packing' else 'kitchen' end,
                p_at + make_interval(hours => 2 + (30 * seed_rand(v_key || 'fix'))::integer),
                jsonb_build_object(
                    'type', 'correct_input', 'event', v_ref, 'wrong_lot', v_decoy,
                    'right_lot', v_true
                )
            );
        end if;
    end if;
    insert into seed_stock (code, sku, made_on, use_by, qty_g)
    values (v_code, p_sku, v_day, v_day + v_product.shelf_life_days, v_output);
end;
$$;

create function seed_day(p_day date) returns void
language plpgsql
as $$
declare
    v_meal record;
    v_lot record;
    v_customer record;
    v_at timestamptz;
    v_ref text;
    v_order text;
    v_count bigint;
begin
    -- Out of date stock is thrown away first thing.
    for v_lot in
        select * from seed_stock where qty_g > 0 and use_by < p_day order by seq
    loop
        perform seed_emit('warehouse', (p_day + time '04:30') at time zone 'Europe/London',
            jsonb_build_object('type', 'dispose', 'lot', v_lot.code, 'qty_g', v_lot.qty_g,
                'reason', 'out of date'));
        update seed_stock set qty_g = 0 where code = v_lot.code;
    end loop;

    -- Yesterday's meals go out, split between customers.
    for v_lot in
        select s.* from seed_stock as s join product as p on p.sku = s.sku
        where p.kind = 'finished' and s.qty_g > 0 and s.made_on < p_day
        order by s.seq
    loop
        for v_customer in
            select c.code, 0.2 + seed_rand(v_lot.code || c.code) as weight,
                row_number() over (order by c.code) as n,
                sum(0.2 + seed_rand(v_lot.code || c.code)) over () as total,
                count(*) over () as buyers
            from customer as c
            where seed_rand(v_lot.code || 'sells' || c.code) < 0.6 or c.code = 'FRES'
            order by c.code
        loop
            -- Packs of 400 g; the last customer takes what is left.
            v_count := case
                when v_customer.n = v_customer.buyers then (
                    select qty_g from seed_stock where code = v_lot.code
                )
                else floor(v_lot.qty_g * v_customer.weight / v_customer.total / 400) * 400
            end;
            continue when v_count = 0;
            v_order := format('SO-%s-%s', to_char(p_day, 'YYMMDD'), v_customer.code);
            v_at := (p_day + time '05:30') at time zone 'Europe/London'
                + make_interval(mins => (90 * seed_rand(v_lot.code || v_order))::integer);
            v_ref := seed_emit('despatch', v_at, jsonb_build_object(
                'type', 'despatch', 'customer', v_customer.code, 'order', v_order,
                'lines', jsonb_build_array(
                    jsonb_build_object('lot', v_lot.code, 'qty_g', v_count)
                )
            ));
            update seed_stock set qty_g = qty_g - v_count where code = v_lot.code;
            -- Now and then a load is keyed in twice, then cancelled.
            if seed_rand(v_ref || 'twice') < 0.006 then
                v_ref := seed_emit('despatch', v_at + interval '3 minutes', jsonb_build_object(
                    'type', 'despatch', 'customer', v_customer.code, 'order', v_order,
                    'lines', jsonb_build_array(
                        jsonb_build_object('lot', v_lot.code, 'qty_g', v_count)
                    )
                ));
                perform seed_emit('despatch', v_at + interval '75 minutes', jsonb_build_object(
                    'type', 'void', 'event', v_ref, 'reason', 'keyed twice'
                ));
            end if;
        end loop;
    end loop;

    for v_meal in
        select p.sku, n.n
        from product as p
        cross join generate_series(1, 3) as n (n)
        where p.kind = 'finished' and extract(isodow from p_day) <= 6
            and (n.n = 1 or seed_rand(p.sku || p_day || n.n) < 0.55)
        order by n.n, p.sku
    loop
        perform seed_make(
            v_meal.sku, (p_day + time '10:00') at time zone 'Europe/London'
            + make_interval(mins => v_meal.n * 110 + (60 * seed_rand(v_meal.sku || p_day))::integer)
        );
    end loop;

    -- Sunday stock count: dry goods are never quite what the books say.
    if extract(isodow from p_day) = 7 then
        for v_lot in
            select s.* from seed_stock as s join product as p on p.sku = s.sku
            where p.kind = 'raw' and s.qty_g > 20000 and s.use_by > p_day
            order by s.seq
        loop
            v_count := round(v_lot.qty_g * (0.992 + 0.01 * seed_rand(v_lot.code || p_day)));
            perform seed_emit('warehouse', (p_day + time '15:00') at time zone 'Europe/London',
                jsonb_build_object('type', 'count', 'lot', v_lot.code, 'counted_g', v_count));
            update seed_stock set qty_g = v_count where code = v_lot.code;
        end loop;
    end if;
end;
$$;

-- Generates and submits the traffic. Processing is separate: call drain_inbox() afterwards.
create function seed_factory(p_days integer, p_from date default '2026-06-01') returns text
language plpgsql
as $$
declare
    v_day date;
    v_result record;
begin
    for v_day in select d::date from generate_series(p_from, p_from + p_days - 1, '1 day') as d loop
        perform seed_day(v_day);
    end loop;

    select count(*) filter (where r = 'accepted') as accepted,
        count(*) filter (where r = 'duplicate') as duplicates,
        count(*) filter (where r = 'conflict') as conflicts
    into v_result
    from (
        select submit_event(m.source, m.ref, m.payload, m.received_at) as r
        from (
            select e.source, e.ref, e.payload, e.received_at from seed_event as e
            union all
            -- resent because the acknowledgement was lost
            select e.source, e.ref, e.payload, e.received_at + interval '40 seconds'
            from seed_event as e where seed_rand(e.ref || 'resend') < 0.015
            union all
            -- same reference, edited on the device after sending
            select e.source, e.ref, e.payload || '{"edited": true}', e.received_at + interval '9 min'
            from seed_event as e where seed_rand(e.ref || 'edit') < 0.002
            union all
            -- damaged or impossible messages, one kind each
            select e.source, 'BAD-' || e.ref,
                case (floor(seed_rand(e.ref || 'kind') * 5))::integer
                    when 0 then e.payload - 'type'
                    when 1 then e.payload || '{"site": "HQ"}'
                    when 2 then e.payload || '{"at": "2026-13-45T10:00:00Z"}'
                    when 3 then e.payload || '{"at": "2031-01-01T00:00:00Z"}'
                    else '{"type": "dispose", "site": "LDS", "reason": "spill", "qty_g": -5,
                        "lot": "?"}'::jsonb || jsonb_build_object('at', e.payload -> 'at')
                end,
                e.received_at + interval '1 second'
            from seed_event as e where seed_rand(e.ref || 'bad') < 0.004
        ) as m
        order by m.received_at, m.ref
    ) as s;
    return format(
        '%s events from %s days: %s accepted, %s resends ignored, %s conflicts',
        (select count(*) from seed_event), p_days, v_result.accepted, v_result.duplicates,
        v_result.conflicts
    );
end;
$$;
