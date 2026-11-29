-- Shared fixture, loaded by each test file that needs it: one fresh charity with two supporters.
insert into charity (name, hmrc_reference, registered_number, year_end_month)
values ('Test Charity', 'ZZ999', 'TEST-1', 3);

create function pg_temp.cid() returns bigint
language sql
stable
as $$
    select charity_id from charity where hmrc_reference = 'ZZ999'
$$;

insert into supporter (charity_id, first_name, last_name, house, postcode, email, consent)
values
(
    pg_temp.cid(),
    'Ada',
    'Lovelace',
    '12',
    'LS6 2AB',
    'ada@example.org',
    '{"email": {"granted": true, "at": "2025-01-01"}}'
),
(
    pg_temp.cid(),
    'Brian',
    'Okafor',
    null,
    'M1 4BT',
    'brian@example.org',
    '{"email": {"granted": false}}'
);

create function pg_temp.sid(p_first text) returns bigint
language sql
stable
as $$
    select supporter_id from supporter where first_name = p_first and charity_id = pg_temp.cid()
$$;
