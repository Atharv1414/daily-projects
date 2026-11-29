-- Recording donations: idempotency, partition routing and Gift Aid classification.
select record_donation(pg_temp.cid(), 'web-1', pg_temp.sid('Ada'), 2500, 'card', '2025-06-10');

select pg_temp.assert_eq(
    record_donation(pg_temp.cid(), 'web-1', pg_temp.sid('Ada'), 2500, 'card', '2025-06-10'),
    (
        select donation_id from donation_intake
        where idempotency_key = 'web-1'
    ),
    'a replayed key returns the original donation'
);
select pg_temp.assert_eq(
    (
        select count(*) from donation
        where charity_id = pg_temp.cid()
    ), 1::bigint,
    'and does not insert a second row'
);
select pg_temp.assert_raises(
    format(
        'select record_donation(%s, %L, %s, 9999, %L, %L)',
        pg_temp.cid(),
        'web-1',
        pg_temp.sid('Ada'),
        'card',
        '2025-06-10'
    ),
    '23505', 'the same key with a different amount is refused'
);

select pg_temp.assert_eq(
    (
        select tableoid::regclass::text from donation
        where charity_id = pg_temp.cid()
    ),
    'donation_y2025m06', 'rows land in their monthly partition'
);
select record_donation(pg_temp.cid(), 'far-future', pg_temp.sid('Ada'), 100, 'card', '2031-01-01');
select pg_temp.assert_eq(
    (
        select tableoid::regclass::text from donation
        where received_on = '2031-01-01'
    ),
    'donation_default', 'dates without a partition fall into the default partition'
);
select pg_temp.assert_raises(
    format(
        'insert into donation (charity_id, received_on, amount_pence, method) '
        'values (%s, %L, 0, %L)',
        pg_temp.cid(), '2025-01-01', 'card'
    ),
    '23514', 'zero-value gifts are refused'
);

-- HMRC donor benefit limits.
select pg_temp.assert_eq(gift_aid_benefit_ok(10000, 2500), true, '25% benefit on £100 is allowed');
select pg_temp.assert_eq(gift_aid_benefit_ok(10000, 2501), false, 'one penny more is not');
select pg_temp.assert_eq(gift_aid_benefit_ok(50000, 2500), true, '£25 benefit on £500 is allowed');
select pg_temp.assert_eq(gift_aid_benefit_ok(2000000, 100000), true, '5% of £20,000 is allowed');
select pg_temp.assert_eq(gift_aid_benefit_ok(10000000, 300000), false, 'benefit capped at £2,500');

-- Classification: one of each outcome.
select make_declaration(pg_temp.sid('Ada'), '2025-01-01', 'online');
select make_declaration(pg_temp.sid('Brian'), '2025-01-01', 'online');
select record_donation(
    pg_temp.cid(), 'payroll', pg_temp.sid('Ada'), 5000, 'payroll_giving', '2025-06-11'
);
select record_donation(
    pg_temp.cid(), 'ticket', pg_temp.sid('Ada'), 4000, 'card', '2025-06-12', null, 2000
);
select record_donation(pg_temp.cid(), 'bucket', null, 1500, 'cash', '2025-06-13');
select record_donation(pg_temp.cid(), 'bucket-big', null, 5000, 'cash', '2025-06-13');
select record_donation(pg_temp.cid(), 'no-house', pg_temp.sid('Brian'), 3000, 'card', '2025-06-14');

select pg_temp.assert_eq(
    classify_gift_aid(pg_temp.cid(), '2025-12-31'), 6, 'six pending gifts classified'
);

select pg_temp.assert_eq(
    (
        select
            string_agg(
                i.idempotency_key || '=' || d.gift_aid_status, ',' order by i.idempotency_key
            )
        from donation as d
        inner join donation_intake as i on d.donation_id = i.donation_id
        where d.charity_id = pg_temp.cid()
    ),
    'bucket=gasds,bucket-big=ineligible,far-future=pending,no-house=ineligible,'
    || 'payroll=ineligible,ticket=ineligible,web-1=eligible',
    'each gift gets the right Gift Aid outcome'
);
select pg_temp.assert_eq(
    (
        select d.gift_aid_reason from donation as d
        inner join donation_intake as i on d.donation_id = i.donation_id
        where i.idempotency_key = 'no-house'
    ),
    'no address for claim', 'the reason is recorded'
);
select pg_temp.assert_eq(
    classify_gift_aid(pg_temp.cid(), '2025-12-31'), 0, 'classification is idempotent'
);
