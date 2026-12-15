-- The seeded factory, processed by four workers at once (see scripts/test.sh), checked against
-- the generator's own record of what physically happened.
select pg_temp.assert_eq(
    (
        select count(*) from event_inbox
        where status = 'pending'
    ), 0::bigint, 'nothing left pending'
);
select pg_temp.assert_eq(
    (
        select count(*) from event_inbox
        where status = 'waiting'
    ), 0::bigint, 'nothing stuck waiting'
);
select pg_temp.assert_eq(
    (
        select count(*) from event_inbox
        where
            status = 'quarantined' and event_ref not like 'BAD-%'
            and error_name <> 'conflicting_resend'
    ), 0::bigint, 'only deliberately bad messages are in quarantine'
);
select pg_temp.assert_eq(
    (
        select count(*) from event_inbox
        where status <> 'quarantined' and event_ref like 'BAD-%'
    ), 0::bigint, 'and all of them are'
);
select pg_temp.assert_eq(
    (
        select count(*) from lot as l
        full join seed_stock as s on l.code = s.code
        where l.on_hand_g is distinct from s.qty_g
    ), 0::bigint, 'booked stock of every lot equals the physical stock, to the gram'
);
select pg_temp.assert_eq(
    (select count(*) from closure_errors()), 0::bigint, 'closure equals a full recount'
);
select pg_temp.assert_eq(
    (select count(*) from integrity_errors), 0::bigint, 'the books balance'
);
select pg_temp.assert_eq(
    (
        select count(*) > 0 from event_inbox
        where status = 'applied' and attempts > 1
    ), true,
    'the test data really does contain messages out of order'
);
select pg_temp.assert_eq(
    (
        select count(*) from (
            select f.code from trace_forward('ONIONPWD-260601-1') as f
            except
            select d.code from lot as a
            inner join lot_closure as c on a.lot_id = c.ancestor_id
            inner join lot as d on c.descendant_id = d.lot_id
            where a.code = 'ONIONPWD-260601-1'
        ) as missing
    ), 1::bigint, 'walking the edges and reading the closure agree (bar the lot itself)'
);
