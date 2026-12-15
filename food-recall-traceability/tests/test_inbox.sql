-- The front door: resends, conflicts, partitions and messages that make no sense.
select pg_temp.assert_eq(
    pg_temp.receive('R1', 'T-A', 'TOMATO', 100), 'applied', 'a good message is applied'
);
select pg_temp.assert_eq(
    pg_temp.receive('R1', 'T-A', 'TOMATO', 100), 'duplicate', 'a resend is recognised'
);
select pg_temp.assert_eq(pg_temp.kg('T-A'), 100::numeric, 'and does not add stock twice');
select pg_temp.assert_eq(
    submit_event('test', 'R2', '{"a": 1, "b": 2}', '2027-01-31 23:59+00'),
    'accepted', 'first copy at the end of January'
);
select pg_temp.assert_eq(
    submit_event('test', 'R2', '{"b":2,   "a":1}', '2027-02-01 00:01+00'),
    'duplicate', 'resend lands in February with other spacing and key order'
);
select pg_temp.assert_eq(
    (
        select resends from event_key
        where source = 'test' and event_ref = 'R2'
    ), 1, 'resends are counted'
);
select pg_temp.assert_eq(
    to_regclass('event_inbox_2027_02')::text, 'event_inbox_2027_02',
    'a partition is made for each new month'
);
select pg_temp.assert_eq(
    pg_temp.receive('R1', 'T-A', 'TOMATO', 999), 'conflict', 'same reference, other content'
);
select pg_temp.assert_eq(
    pg_temp.status_of('R1'), 'quarantined:conflicting_resend', 'the conflict is kept for a person'
);
select pg_temp.assert_eq(pg_temp.kg('T-A'), 100::numeric, 'and changes nothing');
select pg_temp.assert_raises(
    $$select submit_event('test', ' ', '{}')$$, 'FT100', 'a reference is required'
);
select pg_temp.assert_eq(
    submit_event('other', 'R1', '{}', '2027-01-10 08:00+00'),
    'accepted', 'references only have to be unique within one source'
);

select
    pg_temp.assert_eq(
        pg_temp.send('BAD' || t.n, t.payload::jsonb, t.sent_at), t.expected, t.what
    )
from (
    values
    (1, '{}', '2027-01-10T08:00:00Z', 'quarantined:malformed', 'no type'),
    (2, '{"type": "explode"}', '2027-01-10T08:00:00Z', 'quarantined:malformed', 'unknown type'),
    (
        3, '{"type": "dispose", "site": "MOON"}', '2027-01-10T08:00:00Z',
        'quarantined:unknown_reference', 'unknown site'
    ),
    (
        4, '{"type": "dispose", "lot": "T-A", "reason": "spill", "qty_g": 1.5}',
        '2027-01-10T08:00:00Z', 'quarantined:malformed', 'part of a gram'
    ),
    (
        5, '{"type": "dispose", "lot": "T-A", "reason": "spill", "qty_g": "5"}',
        '2027-01-10T08:00:00Z', 'quarantined:malformed', 'a number sent as text'
    ),
    (
        6, '{"type": "dispose", "lot": "T-A", "reason": "spill", "qty_g": -5}',
        '2027-01-10T08:00:00Z', 'quarantined:malformed', 'a negative quantity'
    ),
    (
        7, '{"type": "transform", "inputs": [], "outputs": []}', '2027-01-10T08:00:00Z',
        'quarantined:malformed', 'nothing in'
    ),
    (
        8, '{"type": "transform", "inputs": [{"lot": "T-A", "qty_g": 1}]}', '2027-01-10T08:00:00Z',
        'quarantined:malformed', 'nothing out'
    ),
    (
        9, '{"type": "receive", "lot": "T-A", "product": "RICE", "qty_g": 1, "supplier": "HARV",
        "supplier_lot": "x"}', '2027-01-10T08:00:00Z', 'quarantined:lot_already_exists',
        'a lot number used twice'
    ),
    (
        10,
        '{"type": "receive", "lot": "T-B", "product": "MEAL-MAC", "qty_g": 1, "supplier": "HARV",
        "supplier_lot": "x"}',
        '2027-01-10T08:00:00Z',
        'quarantined:wrong_product_kind',
        'a finished meal cannot be delivered by a supplier'
    ),
    (
        11, '{"type": "despatch", "customer": "FRES", "order": "1",
        "lines": [{"lot": "T-A", "qty_g": 1}]}', '2027-01-10T08:00:00Z',
        'quarantined:wrong_product_kind', 'raw tomato cannot be sold'
    )
) as t (n, payload, sent_at, expected, what)
order by t.n;

select pg_temp.assert_eq(pg_temp.kg('T-A'), 100::numeric, 'bad messages leave no trace in stock');
select pg_temp.assert_eq(
    (
        select count(*) from applied_event
        where event_ref like 'BAD%' and source = 'test'
    ), 0::bigint, 'nor in the list of applied events'
);
select pg_temp.assert_eq(
    pg_temp.send(
        'CLOCK', '{"type": "count", "lot": "T-A", "counted_g": 5}', '2027-01-10T09:00:00Z',
        '2027-01-10T08:30:00Z'
    ), 'quarantined:future_timestamp', 'a scanner clock half an hour fast is refused'
);

-- Fix the cause, then retry.
select pg_temp.assert_eq(
    pg_temp.receive('NEW1', 'T-N', 'NOODLES', 5), 'quarantined:unknown_reference', 'no such product'
);
insert into product (sku, name, kind, shelf_life_days) values ('NOODLES', 'Noodles', 'raw', 100);
select retry_quarantined('test', 'NEW1');
select process_inbox();
select pg_temp.assert_eq(pg_temp.kg('T-N'), 5::numeric, 'retry works once the product exists');
select pg_temp.assert_raises(
    $$select retry_quarantined('test', 'NEW1')$$, 'FT107', 'nothing left to retry'
);
