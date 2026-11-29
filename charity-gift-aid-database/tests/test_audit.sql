-- Audit history: only changed columns are stored, and a past state can be rebuilt.
update supporter set postcode = 'LS7 3QA'
where supporter_id = pg_temp.sid('Ada');
update supporter set email = 'ada2@example.org', postcode = 'LS7 3QA'
where supporter_id = pg_temp.sid('Ada');
update supporter set postcode = 'LS7 3QA'
where supporter_id = pg_temp.sid('Ada');

select pg_temp.assert_eq(
    (
        select count(*) from audit_log
        where table_name = 'supporter' and row_key = pg_temp.sid('Ada')::text and action = 'update'
    ),
    2::bigint, 'an update that changes nothing writes no audit row'
);
select pg_temp.assert_eq(
    (
        select array_agg(k.key order by k.key)
        from audit_log as a, jsonb_object_keys(a.changes) as k (key)
        where
            a.table_name = 'supporter'
            and a.row_key = pg_temp.sid('Ada')::text
            and a.action = 'update'
            and a.audit_id = (
                select max(x.audit_id) from audit_log as x
                where x.table_name = 'supporter' and x.action = 'update'
            )
    ),
    array['email'], 'only the changed column is recorded'
);
select pg_temp.assert_eq(
    (
        select changes -> 'postcode' ->> 'from' from audit_log
        where table_name = 'supporter' and row_key = pg_temp.sid('Ada')::text and action = 'update'
        order by audit_id limit 1
    ),
    'LS6 2AB', 'the old value is kept'
);
select pg_temp.assert_eq(
    supporter_as_of(pg_temp.sid('Ada'), now()) ->> 'email', 'ada2@example.org',
    'replaying the history rebuilds the current state'
);
select pg_temp.assert_eq(
    supporter_as_of(pg_temp.sid('Ada'), now() - interval '1 day'), null::jsonb,
    'before the supporter existed there is nothing to rebuild'
);

-- Donation changes are audited too (inserts are not, by design).
select record_donation(pg_temp.cid(), 'aud-1', pg_temp.sid('Ada'), 2000, 'card', '2025-03-01');
select refund_donation((
    select donation_id from donation_intake
    where idempotency_key = 'aud-1'
), 'test');
select pg_temp.assert_eq(
    (
        select count(*) from audit_log
        where table_name like 'donation%' and action = 'update'
    ), 2::bigint,
    'refund writes audit rows for the donation'
);
