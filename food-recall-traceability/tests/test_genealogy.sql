-- The family tree: T-TOM and T-ONION make a sauce; the sauce goes into a meal directly and also
-- through a second sauce, so there are two routes.
--
--   T-TOM (80) ---+                    +--------------(30)--------------+
--                 +--> T-SAUCE (100) --+                                +--> T-MEAL (100)
--   T-ONION (20) -+                    +--(50)--> T-TIKKA (100) --(40)--+
--                           T-MILK (50) -----------^       T-RICE (30) -+
select pg_temp.receive('R1', 'T-TOM', 'TOMATO', 200);
select pg_temp.receive('R2', 'T-ONION', 'ONION', 200);
select pg_temp.receive('R3', 'T-MILK', 'MILK', 200);
select pg_temp.receive('R4', 'T-RICE', 'RICE', 200);
select pg_temp.make('M1', '{"T-TOM": 80, "T-ONION": 20}', 'T-SAUCE', 'SAUCE-TOM', 100);
select pg_temp.make('M2', '{"T-SAUCE": 50, "T-MILK": 50}', 'T-TIKKA', 'SAUCE-TIKKA', 100);
select pg_temp.make(
    'M3', '{"T-SAUCE": 30, "T-TIKKA": 40, "T-RICE": 30}', 'T-MEAL', 'MEAL-TIKKA', 100
);

select pg_temp.assert_eq(pg_temp.routes('T-TOM', 'T-SAUCE'), 1::bigint, 'one direct route');
select pg_temp.assert_eq(pg_temp.routes('T-TOM', 'T-MEAL'), 2::bigint, 'two routes to the meal');
select pg_temp.assert_eq(pg_temp.routes('T-MILK', 'T-SAUCE'), null::bigint, 'milk is not in sauce');

-- 0.3 of the meal is sauce, plus 0.4 that is half sauce: 0.5 sauce, of which 0.8 is tomato.
select pg_temp.assert_eq(
    (
        select share from trace_forward('T-TOM')
        where code = 'T-MEAL'
    ), 0.4::numeric,
    'shares multiply along a route and add across routes'
);
select pg_temp.assert_eq(
    (
        select exposed_g from trace_forward('T-TOM')
        where code = 'T-MEAL'
    ), 40000::bigint,
    'and give the weight of tomato in the meal'
);
select pg_temp.assert_eq(
    (select string_agg(code, ' ' order by depth, code) from trace_forward('T-TOM')),
    'T-TOM T-SAUCE T-TIKKA T-MEAL', 'forward trace lists every lot once, nearest first'
);
select pg_temp.assert_eq(
    (
        select sum(share) from trace_back('T-MEAL')
        where kind = 'raw'
    ), 1::numeric,
    'the raw ingredients of a meal add up to the whole meal'
);
select pg_temp.assert_eq(
    (
        select supplier_lot from trace_back('T-MEAL')
        where code = 'T-ONION'
    ), 'S/T-ONION',
    'backward trace reaches the supplier lot number'
);
select pg_temp.assert_raises(
    $$select * from trace_forward('T-NOPE')$$, 'FT001', 'tracing an unknown lot says so'
);

-- One batch with two outputs shares its inputs by weight.
select pg_temp.send('M4', '{
    "type": "transform",
    "inputs": [{"lot": "T-TOM", "qty_g": 30000}, {"lot": "T-TOM", "qty_g": 10000}],
    "outputs": [
        {"lot": "T-MAIN", "product": "SAUCE-TOM", "qty_g": 30000},
        {"lot": "T-TRIM", "product": "SAUCE-REWORK", "qty_g": 10000}
    ]}');
select pg_temp.assert_eq(
    (
        select e.qty_g from lot_edge as e inner join lot as c on e.child_id = c.lot_id
        where c.code = 'T-TRIM'
    ), 10000::bigint, 'a quarter of the output carries a quarter of the input'
);
select pg_temp.assert_eq(
    pg_temp.kg('T-TOM'), 80::numeric, 'the same lot scanned twice in one batch is one input'
);
-- Rework: yesterday's trimmings go into today's sauce.
select pg_temp.make('M5', '{"T-TRIM": 10, "T-ONION": 10}', 'T-NEXT', 'SAUCE-TOM', 20);
select pg_temp.assert_eq(
    pg_temp.routes('T-TOM', 'T-NEXT'), 1::bigint, 'tomato is found through rework'
);
select pg_temp.assert_eq(
    pg_temp.make('M6', '{"T-NEXT": 5}', 'T-NEXT', 'SAUCE-TOM', 5), 'quarantined:lot_already_exists',
    'a lot cannot be made out of itself'
);
select pg_temp.assert_eq(
    (select count(*) from closure_errors()), 0::bigint, 'closure equals a full recount'
);
