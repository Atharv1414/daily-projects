-- Recalls: scope, holds, late news, and not letting go too early.

select pg_temp.receive('R1', 'T-PWD', 'ONIONPWD', 100);
select pg_temp.receive('R2', 'T-PWD2', 'ONIONPWD', 100);
select pg_temp.receive('R3', 'T-BEEF', 'BEEF', 500);
select pg_temp.make('M1', '{"T-PWD": 10, "T-BEEF": 90}', 'T-M1', 'MEAL-COTTAGE', 100);
select pg_temp.make('M2', '{"T-PWD2": 10, "T-BEEF": 90}', 'T-M2', 'MEAL-COTTAGE', 100);
select pg_temp.sell('S1', 'T-M1', 30, 'FRES');
select pg_temp.sell('S2', 'T-M1', 50, 'CAMP');
select pg_temp.sell('S3', 'T-M1', 5, 'WARD');
select pg_temp.send('V1', '{"type": "void", "event": "S3"}');

insert into recall_ids (which, id) values ('main', open_recall(
    array['T-PWD'], 'Peanut in onion powder', 'Supplier notice', 'q.manager'
));
select pg_temp.assert_eq(
    (
        select string_agg(l.code, ' ' order by l.code) from recall_lot as rl
        inner join lot as l on rl.lot_id = l.lot_id
        where rl.case_id = pg_temp.case_no('main')
    ), 'T-M1 T-PWD', 'the suspect lot and what it went into, nothing else'
);
select pg_temp.assert_eq(
    (
        select string_agg(customer || ' ' || trim_scale(sent_kg), ', ' order by call_order)
        from recall_call_list(pg_temp.case_no('main'), '2027-01-12')
    ), 'Campus Catering 50, Freshway Stores 30',
    'biggest customer first; the voided sale does not cause a phone call'
);
select pg_temp.assert_eq(
    (
        select sum(still_in_date_kg)
        from recall_call_list(pg_temp.case_no('main'), '2027-06-01')
    ), 0.0::numeric, 'months later nothing sent is still in date'
);
select pg_temp.assert_eq(
    (
        select
            concat_ws(
                ' ', lots, finished_lots, held_kg, despatched_kg, customers,
                finished_accounted_pct
            )
        from recall_summary
        where case_id = pg_temp.case_no('main')
    ), '2 1 20.0 80.0 2 100.00', 'the summary an auditor would ask for'
);

-- Late news: the suspect powder also went into a third batch.
select pg_temp.make('M3', '{"T-PWD": 5, "T-BEEF": 45}', 'T-M3', 'MEAL-COTTAGE', 50);
select pg_temp.assert_eq(
    (
        select is_held(lot_id) from lot
        where code = 'T-M3'
    ), true, 'a batch reported after the recall opened is held at once'
);
select pg_temp.assert_eq(
    (
        select string_agg(a.kind || ' ' || l.code, ', ')
        from alert as a inner join lot as l on a.lot_id = l.lot_id
        where l.code like 'T-%'
    ), 'held_lot_used T-PWD', 'and using the held powder raised an alert'
);
select pg_temp.assert_eq(
    pg_temp.sell('S4', 'T-M3', 10), 'applied', 'a held lot that left anyway is still recorded'
);
select pg_temp.assert_eq(
    (
        select count(*) from alert as a inner join lot as l on a.lot_id = l.lot_id
        where l.code = 'T-M3' and a.kind = 'held_lot_despatched'
    ), 1::bigint, 'loudly'
);

-- A correction shows batch 3 used the safe powder after all.
select pg_temp.send(
    'X1', '{"type": "correct_input", "event": "M3", "wrong_lot": "T-PWD", "right_lot": "T-PWD2"}'
);
select pg_temp.assert_eq(
    (
        select rl.linked::text || ' ' || is_held(l.lot_id)::text from recall_lot as rl
        inner join lot as l on rl.lot_id = l.lot_id
        where l.code = 'T-M3'
    ), 'false true', 'the lot is marked for review but stays on hold'
);
select pg_temp.assert_eq(
    (
        select lots_to_review from recall_summary
        where case_id = pg_temp.case_no('main')
    ),
    1::bigint, 'and shows up in the summary'
);
select pg_temp.assert_raises(
    format('select release_lot(%s, %L, %L, %L)', pg_temp.case_no('main'), 'T-M3', 'q', ' '),
    'FT100', 'release needs a reason'
);
select release_lot(pg_temp.case_no('main'), 'T-M3', 'q.manager', 'Scan corrected, CCTV seen');
select pg_temp.assert_eq(
    (
        select is_held(lot_id) from lot
        where code = 'T-M3'
    ), false, 'a person releases it'
);
-- The other direction: batch 2 turns out to have used the bad powder.
select pg_temp.send(
    'X2', '{"type": "correct_input", "event": "M2", "wrong_lot": "T-PWD2", "right_lot": "T-PWD"}'
);
select pg_temp.assert_eq(
    (
        select is_held(lot_id) from lot
        where code = 'T-M2'
    ), true, 'a correction can bring a lot into the recall'
);

-- Two recalls can hold the same lot.
insert into recall_ids (which, id) values (
    'beef', open_recall(array['T-BEEF'], 'Beef drill', 'Drill', 'q', true)
);
select release_lot(pg_temp.case_no('beef'), 'T-M1', 'q', 'Drill over');
select pg_temp.assert_eq(
    (
        select is_held(lot_id) from lot
        where code = 'T-M1'
    ), true, 'released by one recall, still held by the other'
);

-- Closing.
select pg_temp.assert_raises(
    format('select close_recall(%s, %L)', pg_temp.case_no('main'), 'done'),
    'FT107', 'cannot close with stock still on the shelf'
);
select
    pg_temp.send(
        'D' || l.code, jsonb_build_object(
            'type', 'dispose', 'lot', l.code, 'qty_g', l.on_hand_g, 'reason', 'recall'
        ), '2027-01-11T09:00:00Z'
    )
from lot as l
where l.code in ('T-PWD', 'T-M1', 'T-M2');
select close_recall(pg_temp.case_no('main'), 'All stock destroyed');
select pg_temp.assert_eq(
    (
        select status::text from recall_case
        where case_id = pg_temp.case_no('main')
    ), 'closed', 'closes once everything is accounted for'
);
select pg_temp.assert_raises(
    $$select open_recall('{}', 'x', 'x', 'x')$$, 'FT100', 'a recall needs a lot'
);
select pg_temp.assert_raises(
    $$select open_recall('{T-NOPE}', 'x', 'x', 'x')$$, 'FT001', 'and the lot must exist'
);
