-- Reports that find trouble nobody has reported.
select pg_temp.receive('R1', 'T-PWD', 'ONIONPWD', 100);
select pg_temp.receive('R2', 'T-BEEF', 'BEEF', 900);
select pg_temp.receive('R3', 'T-MILK', 'MILK', 900);
select pg_temp.make('M1', '{"T-PWD": 10, "T-BEEF": 90}', 'T-SAUCE', 'SAUCE-TOM', 100);
select pg_temp.make('M2', '{"T-SAUCE": 50, "T-MILK": 50}', 'T-MEAL', 'MEAL-COTTAGE', 100);
select pg_temp.assert_eq(
    (
        select count(*) from undeclared_allergen
        where code like 'T-%'
    ), 0::bigint,
    'milk is on the cottage pie label, so nothing is undeclared'
);
insert into lot_extra_allergen (lot_id, allergen, note)
select
    lot_id,
    'peanut' as allergen,
    'supplier notice' as note
from lot
where code = 'T-PWD';
select pg_temp.assert_eq(
    (
        select sku || ' ' || allergen || ' ' || from_lots::text from undeclared_allergen
        where code = 'T-MEAL'
    ), 'MEAL-COTTAGE peanut {T-PWD}', 'found two steps away, with the lot to blame'
);
select pg_temp.assert_raises(
    $$insert into lot_extra_allergen (lot_id, allergen, note)
    select lot_id, 'kryptonite', 'x' from lot limit 1$$,
    '23503', 'only the 14 regulated allergens'
);
-- A cheese sauce meal whose label forgets the milk.
delete from product_allergen
where
    allergen = 'milk' and product_id = (
        select product_id from product
        where sku = 'MEAL-COTTAGE'
    );
select pg_temp.assert_eq(
    (
        select count(*) from undeclared_allergen
        where code = 'T-MEAL' and allergen = 'milk'
    ), 1::bigint, 'a label change that drops an allergen is caught as well'
);

-- Yield: the seed has plenty of normal tikka sauce batches; this one lost half its weight.
select pg_temp.make('M3', '{"T-SAUCE": 40, "T-MILK": 60}', 'T-ODD', 'SAUCE-TIKKA', 50);
select pg_temp.assert_eq(
    (
        select outside_tolerance and unusual from batch_yield
        where event_ref = 'M3'
    ), true, 'half the batch missing is flagged'
);
select pg_temp.make('M4', '{"T-MILK": 100}', 'T-OK', 'SAUCE-TIKKA', 93);
select pg_temp.assert_eq(
    (
        select outside_tolerance from batch_yield
        where event_ref = 'M4'
    ), false, 'a normal batch is not'
);
select pg_temp.assert_eq(
    (
        select count(*) from batch_yield
        where unusual and event_ref not like 'M%'
    ), 0::bigint,
    'no false alarms in the seeded factory'
);
select
    pg_temp.assert_eq(
        (
            select lots from recall_size
            where is_total
        ),
        (
            select count(*) from lot as l
            inner join product as p on l.product_id = p.product_id
            where p.kind = 'raw' and not l.voided
        ),
        'recall size covers every raw lot'
    );
