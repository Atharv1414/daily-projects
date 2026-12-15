-- Roles: devices hand in messages, quality staff act through functions, viewers look.
select pg_temp.receive('R1', 'T-A', 'TOMATO', 10);

set local role oak_ingest;
select submit_event('test', 'DEVICE', '{"type": "count"}', '2027-01-10 08:00+00');
reset role;
select pg_temp.assert_eq(pg_temp.status_of('DEVICE'), 'pending', 'a device can hand in a message');

grant execute on function pg_temp.assert_raises(text, text, text) to public;
set local role oak_ingest;
select pg_temp.assert_raises('select * from event_inbox', '42501', 'but not read the inbox');
select pg_temp.assert_raises('select process_inbox()', '42501', 'or process it');
select pg_temp.assert_raises(
    $$select open_recall('{T-A}', 'x', 'x', 'x')$$, '42501', 'or open a recall'
);
reset role;

set local role oak_viewer;
select pg_temp.assert_raises(
    $$select open_recall('{T-A}', 'x', 'x', 'x')$$, '42501', 'a viewer cannot open a recall'
);
select pg_temp.assert_raises('delete from alert', '42501', 'or tidy away an alert');
select pg_temp.assert_raises(
    'update lot set on_hand_g = 0', '42501', 'or change stock'
);
select count(*) from trace_forward('T-A');
reset role;

set local role oak_qa;
select open_recall('{T-A}', 'Opened by quality', 'x', 'q');
select pg_temp.assert_raises(
    'update recall_lot set released_at = now()', '42501', 'quality cannot bypass release_lot'
);
reset role;
select pg_temp.assert_eq(
    (
        select count(*) from recall_case
        where title = 'Opened by quality'
    ), 1::bigint,
    'quality can open a recall through the function'
);
