-- Search, consent and UK GDPR erasure.
select pg_temp.assert_eq(
    (select supporter_id from search_supporters('lovelace')),
    pg_temp.sid('Ada'),
    'search by surname'
);
select pg_temp.assert_eq(
    (
        select count(*) from search_supporters('LS6 2AB')
        where supporter_id = pg_temp.sid('Ada')
    ),
    1::bigint,
    'search by postcode'
);
select pg_temp.assert_eq(
    (select count(*) from search_supporters('"(unbalanced')), 0::bigint,
    'odd punctuation does not raise an error'
);

select pg_temp.assert_eq(
    (
        select count(*) from contactable_supporters('email')
        where supporter_id in (pg_temp.sid('Ada'), pg_temp.sid('Brian'))
    ),
    1::bigint, 'only granted consent is contactable'
);
update supporter set is_deceased = true
where supporter_id = pg_temp.sid('Ada');
select pg_temp.assert_eq(
    (
        select count(*) from contactable_supporters('email')
        where supporter_id = pg_temp.sid('Ada')
    ),
    0::bigint, 'deceased supporters are never contacted'
);
update supporter set is_deceased = false
where supporter_id = pg_temp.sid('Ada');

-- Erasure keeps the gifts and the claim history, removes the person.
select make_declaration(pg_temp.sid('Ada'), '2025-01-01', 'online');
select record_donation(pg_temp.cid(), 'gdpr-1', pg_temp.sid('Ada'), 4000, 'card', '2025-06-01');
insert into mandate (charity_id, supporter_id, reference, amount_pence, collection_day, starts_on)
values (pg_temp.cid(), pg_temp.sid('Ada'), 'GDPRADA001', 1000, 1, '2025-01-01');
select build_gift_aid_claim(pg_temp.cid(), '2025-09-30');

select pg_temp.assert_eq(
    erase_supporter(pg_temp.sid('Ada')),
    'erased; Gift Aid claim lines retained for HMRC (six years)',
    'erasure reports what had to be kept'
);
select pg_temp.assert_eq(
    (
        select row(first_name, last_name, email, postcode)::text from supporter
        where erased_at is not null and charity_id = pg_temp.cid()
    ),
    '(,,,)', 'personal fields are cleared'
);
select pg_temp.assert_eq(
    (
        select count(*) from donation
        where charity_id = pg_temp.cid()
    ),
    1::bigint,
    'the donation is kept'
);
select pg_temp.assert_eq(
    (
        select status from mandate
        where reference = 'GDPRADA001'
    ),
    'cancelled',
    'mandates are cancelled'
);
select pg_temp.assert_eq(
    (select count(*) from search_supporters('lovelace')),
    0::bigint,
    'an erased supporter cannot be found'
);
select pg_temp.assert_raises(
    'select erase_supporter('
    || '(select supporter_id from supporter where erased_at is not null limit 1))',
    'P0002', 'erasing twice is refused'
);
