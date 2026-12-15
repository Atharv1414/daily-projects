-- Stock, messages out of order, and counts.
select pg_temp.receive('R1', 'T-TOM', 'TOMATO', 100);
select pg_temp.assert_eq(
    pg_temp.make('M1', '{"T-TOM": 60}', 'T-SAUCE', 'SAUCE-TOM', 55), 'applied', 'cook a batch'
);
select pg_temp.assert_eq(pg_temp.kg('T-TOM'), 40::numeric, 'ingredients are taken');
select pg_temp.assert_eq(pg_temp.kg('T-SAUCE'), 55::numeric, 'product is added');

-- A chain arriving in exactly the wrong order.
select pg_temp.assert_eq(
    pg_temp.sell('S1', 'T-MEAL', 10), 'waiting:unknown_lot', 'sold before we heard it was made'
);
select pg_temp.assert_eq(
    pg_temp.make('M2', '{"T-SAUCE": 20, "T-PASTA": 20}', 'T-MEAL', 'MEAL-MAC', 38),
    'waiting:unknown_lot', 'made before we heard the pasta had arrived'
);
select pg_temp.assert_eq(pg_temp.kg('T-SAUCE'), 55::numeric, 'a waiting batch takes nothing');
select pg_temp.assert_eq(
    pg_temp.receive('R2', 'T-PASTA', 'PASTA', 30), 'applied', 'the pasta scan finally arrives'
);
select pg_temp.assert_eq(pg_temp.status_of('M2'), 'applied', 'which lets the batch through');
select pg_temp.assert_eq(pg_temp.status_of('S1'), 'applied', 'and then the sale');
select pg_temp.assert_eq(pg_temp.kg('T-MEAL'), 28::numeric, 'with the right stock left');

select pg_temp.assert_eq(
    pg_temp.sell('S2', 'T-MEAL', 29), 'waiting:insufficient_stock', 'more than there is'
);
select pg_temp.assert_eq(
    expire_waiting(interval '3 days', '2027-01-12 00:00+00'), 0, 'two days is not yet too long'
);
select pg_temp.assert_eq(
    expire_waiting(interval '3 days', '2027-01-20 00:00+00'), 1, 'ten days is'
);
select pg_temp.assert_eq(
    pg_temp.status_of('S2'), 'quarantined:waited_too_long', 'and someone is told'
);

-- Counting.
select pg_temp.assert_eq(
    pg_temp.send(
        'C1', '{"type": "count", "lot": "T-TOM", "counted_g": 39000}', '2027-01-10T15:00:00Z'
    ), 'applied', 'stock count'
);
select pg_temp.assert_eq(pg_temp.kg('T-TOM'), 39::numeric, 'the count wins');
select pg_temp.assert_eq(
    (
        select unexplained_g from lot_balance
        where code = 'T-TOM'
    ), 1000::bigint,
    'the missing kilo is recorded as unexplained'
);

-- 9 kg were used at 14:00, before the 15:00 count, but we only hear of it now.
select pg_temp.make(
    'M3', '{"T-TOM": 9}', 'T-LATE', 'SAUCE-TOM', 8, '2027-01-10T14:00:00Z'
);
select pg_temp.assert_eq(
    pg_temp.kg('T-TOM'), 39::numeric, 'a late scan from before the count does not change stock'
);
select pg_temp.assert_eq(
    (
        select unexplained_g from lot_balance
        where code = 'T-TOM'
    ), -8000::bigint,
    'it explains the gap instead'
);
select pg_temp.assert_eq(
    pg_temp.routes('T-TOM', 'T-LATE'), 1::bigint, 'and the batch is still traceable'
);
select pg_temp.make(
    'M4', '{"T-TOM": 9}', 'T-AFTER', 'SAUCE-TOM', 8, '2027-01-10T16:00:00Z'
);
select pg_temp.assert_eq(
    pg_temp.kg('T-TOM'), 30::numeric, 'a scan from after the count takes stock as usual'
);
-- A count from 15:30 that turns up after the 16:00 batch.
select pg_temp.send(
    'C2', '{"type": "count", "lot": "T-TOM", "counted_g": 38000}', '2027-01-10T15:30:00Z'
);
select pg_temp.assert_eq(
    pg_temp.kg('T-TOM'), 29::numeric, 'a late count is compared with stock at that time, not now'
);
select pg_temp.send(
    'C3', '{"type": "count", "lot": "T-TOM", "counted_g": 1}', '2027-01-10T15:10:00Z'
);
select pg_temp.assert_eq(
    pg_temp.kg('T-TOM'), 29::numeric, 'a count older than the latest one changes nothing'
);
select pg_temp.assert_eq(
    pg_temp.send(
        'C4', '{"type": "count", "lot": "T-MEAL", "counted_g": 0}', '2027-01-10T18:00:00Z'
    ), 'applied', 'counting zero is allowed'
);

-- The ledger cannot be edited.
select pg_temp.assert_raises(
    'update stock_move set qty_g = 1 where move_id = 1', '55000', 'ledger rows cannot be changed'
);
select pg_temp.assert_raises('delete from stock_move', '55000', 'or deleted');
select pg_temp.assert_raises(
    $$update lot set on_hand_g = -1 where code = 'T-TOM'$$, '23514', 'stock cannot go negative'
);
select pg_temp.assert_eq(
    (select count(*) from integrity_errors), 0::bigint, 'the books still balance'
);
