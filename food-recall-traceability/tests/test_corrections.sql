-- Putting mistakes right without rewriting history.
select pg_temp.receive('R1', 'T-A', 'TOMATO', 100);
select pg_temp.receive('R2', 'T-B', 'TOMATO', 100);
select pg_temp.receive('R3', 'T-C', 'ONION', 100);
select pg_temp.make('M1', '{"T-A": 40, "T-C": 10}', 'T-SAUCE', 'SAUCE-TOM', 50);

-- Void.
select pg_temp.assert_eq(
    pg_temp.send('V1', '{"type": "void", "event": "M1"}'), 'applied', 'void an unused batch'
);
select pg_temp.assert_eq(pg_temp.kg('T-A'), 100::numeric, 'ingredients come back');
select pg_temp.assert_eq(
    pg_temp.routes('T-A', 'T-SAUCE'), null::bigint, 'and the link is gone'
);
select pg_temp.assert_eq(
    (
        select count(*) from lot_edge
        where removed_by is not null and event_id = pg_temp.event_no('M1')
    ), 2::bigint, 'but the original claim is still on record'
);
select pg_temp.assert_eq(
    pg_temp.send('V2', '{"type": "void", "event": "M1"}'), 'quarantined:cannot_correct',
    'an event can only be voided once'
);

-- A batch that has been used.
select pg_temp.make('M2', '{"T-A": 40, "T-C": 10}', 'T-SAUCE2', 'SAUCE-TOM', 50);
select pg_temp.make('M3', '{"T-SAUCE2": 50}', 'T-MEAL', 'MEAL-COTTAGE', 48);
select pg_temp.assert_eq(
    pg_temp.send('V3', '{"type": "void", "event": "M2"}'), 'quarantined:lot_in_use',
    'a batch that went into something cannot be voided'
);
select pg_temp.assert_eq(pg_temp.kg('T-A'), 60::numeric, 'a refused void changes nothing');

-- It was lot B, not lot A.
select pg_temp.assert_eq(
    pg_temp.send(
        'X1', '{"type": "correct_input", "event": "M2", "wrong_lot": "T-A", "right_lot": "T-B"}'
    ), 'applied', 'but its ingredients can be corrected'
);
select pg_temp.assert_eq(pg_temp.kg('T-A'), 100::numeric, 'the wrong lot is whole again');
select pg_temp.assert_eq(pg_temp.kg('T-B'), 60::numeric, 'the right one is used');
select pg_temp.assert_eq(
    pg_temp.routes('T-A', 'T-MEAL'), null::bigint, 'the wrong lot is no longer in the meal'
);
select pg_temp.assert_eq(
    pg_temp.routes('T-B', 'T-MEAL'), 1::bigint, 'the right lot is, two steps down'
);
select pg_temp.assert_eq(
    pg_temp.send(
        'X2', '{"type": "correct_input", "event": "M2", "wrong_lot": "T-A", "right_lot": "T-B"}'
    ), 'quarantined:cannot_correct', 'the same correction cannot be made twice'
);
select pg_temp.assert_eq(
    pg_temp.send(
        'X3', '{"type": "correct_input", "event": "M2", "wrong_lot": "T-B", "right_lot": "T-MEAL"}'
    ), 'quarantined:would_create_cycle', 'a sauce cannot contain the meal made from it'
);
select pg_temp.assert_eq(
    pg_temp.send(
        'X4', '{"type": "correct_input", "event": "M2", "wrong_lot": "T-B", "right_lot": "T-C"}'
    ), 'applied', 'correct to a lot that is already an ingredient'
);
select pg_temp.assert_eq(
    (
        select e.qty_g from lot_edge as e
        inner join lot as p on e.parent_id = p.lot_id and p.code = 'T-C'
        inner join lot as c on e.child_id = c.lot_id and c.code = 'T-SAUCE2'
        where e.removed_by is null
    ), 50000::bigint, 'the two amounts become one'
);
select pg_temp.assert_eq(pg_temp.routes('T-C', 'T-MEAL'), 1::bigint, 'still a single route');
select pg_temp.assert_eq(pg_temp.kg('T-B'), 100::numeric, 'and lot B is whole again');

-- Voiding a batch after correcting it must return stock to the corrected lot.
select pg_temp.make('M4', '{"T-A": 20}', 'T-SAUCE3', 'SAUCE-TOM', 19);
select pg_temp.send(
    'X5', '{"type": "correct_input", "event": "M4", "wrong_lot": "T-A", "right_lot": "T-B"}'
);
select pg_temp.assert_eq(
    pg_temp.send('V4', '{"type": "void", "event": "M4"}'), 'applied', 'void a corrected batch'
);
select pg_temp.assert_eq(
    pg_temp.kg('T-A') || ' ' || pg_temp.kg('T-B'), '100 100', 'both lots are whole'
);

-- Void after a count: the shelf was already counted, so stock must not move.
select pg_temp.sell('S1', 'T-MEAL', 8, 'FRES', '2027-01-10T12:00:00Z');
select pg_temp.send(
    'C1', '{"type": "count", "lot": "T-MEAL", "counted_g": 48000}', '2027-01-10T13:00:00Z'
);
select pg_temp.send('V5', '{"type": "void", "event": "S1"}', '2027-01-10T14:00:00Z');
select pg_temp.assert_eq(
    pg_temp.kg('T-MEAL'), 48::numeric, 'voiding a sale that the count showed never left'
);
select pg_temp.assert_eq(
    (
        select unexplained_g from lot_balance
        where code = 'T-MEAL'
    ), 0::bigint,
    'also clears the difference the count had found'
);
select pg_temp.assert_eq(
    pg_temp.send('V6', '{"type": "void", "event": "C1"}'), 'quarantined:cannot_correct',
    'a count is replaced by a new count, not voided'
);

-- A load keyed twice, with stock for only one.
select pg_temp.sell('S2', 'T-MEAL', 40, 'FRES', '2027-01-10T15:00:00Z');
select pg_temp.assert_eq(
    pg_temp.sell('S3', 'T-MEAL', 40, 'FRES', '2027-01-10T15:03:00Z'),
    'waiting:insufficient_stock', 'the second copy waits'
);
select pg_temp.send('V7', '{"type": "void", "event": "S3"}', '2027-01-10T16:00:00Z');
select pg_temp.assert_eq(
    split_part(pg_temp.status_of('S3'), ':', 1), 'cancelled', 'and is cancelled where it is'
);
-- The cancellation overtakes the message it cancels.
select pg_temp.assert_eq(
    pg_temp.send('V8', '{"type": "void", "event": "S4"}', '2027-01-10T16:00:00Z'),
    'waiting:unknown_event', 'cancelling something not heard of yet'
);
select pg_temp.sell('S4', 'T-MEAL', 40, 'FRES', '2027-01-10T15:30:00Z');
select pg_temp.assert_eq(pg_temp.status_of('V8'), 'applied', 'is settled when it turns up');
select pg_temp.assert_eq(pg_temp.kg('T-MEAL'), 8::numeric, 'only one load left');

select pg_temp.assert_eq(
    (select count(*) from closure_errors()), 0::bigint, 'closure equals a full recount'
);
select pg_temp.assert_eq(
    (select count(*) from integrity_errors), 0::bigint, 'the books still balance'
);
