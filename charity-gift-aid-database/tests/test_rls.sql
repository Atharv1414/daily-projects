-- Tenant isolation and least privilege, tested as the real application roles.
select record_donation(pg_temp.cid(), 'rls-1', pg_temp.sid('Ada'), 2000, 'card', '2025-03-01');
select set_config('app.charity_id', pg_temp.cid()::text, true);
select set_config('app.user', 'fundraiser.jo', true);

set local role giving_fundraiser;

select pg_temp.assert_eq((select count(*) from supporter), 2::bigint, 'sees own charity');
select pg_temp.assert_eq((select count(*) from donation), 1::bigint, 'and only its donations');
select pg_temp.assert_eq((select count(*) from charity), 1::bigint, 'and only its charity row');
select pg_temp.assert_raises(
    'insert into supporter (charity_id, last_name) values (1, $q$Intruder$q$)',
    '42501', 'writing a row for another charity is blocked by the policy'
);
select pg_temp.assert_raises(
    'select count(*) from gift_aid_claim', '42501', 'fundraisers cannot read Gift Aid claims'
);
select pg_temp.assert_raises(
    'select count(*) from audit_log', '42501', 'fundraisers cannot read the audit log'
);
select pg_temp.assert_raises(
    'select count(*) from campaign_daily', '42501', 'the raw materialised view is hidden'
);
select pg_temp.assert_raises(
    'update donation set amount_pence = 1', '42501', 'fundraisers cannot change recorded amounts'
);

-- Writes through the application functions still work under RLS, and are audited.
update supporter set email = 'ada.l@example.org'
where first_name = 'Ada';

reset role;
select set_config('app.charity_id', '', true);
set local role giving_fundraiser;
select pg_temp.assert_eq(
    (select count(*) from supporter), 0::bigint, 'with no charity set, nothing is visible at all'
);

reset role;
select set_config('app.charity_id', pg_temp.cid()::text, true);
set local role giving_auditor;
select pg_temp.assert_eq(
    (
        select actor from audit_log
        where table_name = 'supporter' and action = 'update'
    ),
    'fundraiser.jo', 'the audit row names the application user'
);
select pg_temp.assert_raises(
    'delete from supporter', '42501', 'auditors cannot change anything'
);

reset role;
select pg_temp.assert_raises(
    'delete from audit_log', '42501', 'the audit log is append-only, even for the owner'
);

-- The worker serves every charity, but only on the tables it needs.
set local role giving_worker;
select pg_temp.assert_eq(
    (select count(*) > 2 from mandate), true, 'the worker sees mandates across charities'
);
select pg_temp.assert_raises(
    'select count(*) from gift_aid_declaration', '42501', 'but not declarations'
);
reset role;
