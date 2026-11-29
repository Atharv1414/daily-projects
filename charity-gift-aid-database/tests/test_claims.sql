-- Building Gift Aid claims: individual and aggregated lines, the four-year window, no double
-- claiming, the Small Donations Scheme cap, and refunds netted off the next claim.
select make_declaration(pg_temp.sid('Ada'), '2025-01-01', 'online');
update supporter set house = '4'
where supporter_id = pg_temp.sid('Brian');
select make_declaration(pg_temp.sid('Brian'), '2025-01-01', 'online');

-- Two gifts over £20, 120 small gifts of £10 (so £1,200 to aggregate), and one too old to claim.
select record_donation(pg_temp.cid(), 'big-1', pg_temp.sid('Ada'), 10000, 'card', '2025-05-01');
select record_donation(pg_temp.cid(), 'big-2', pg_temp.sid('Brian'), 2500, 'cheque', '2025-05-02');
select
    record_donation(
        pg_temp.cid(),
        'small-' || n,
        case when n % 2 = 0 then pg_temp.sid('Ada') else pg_temp.sid('Brian') end,
        1000, 'card', ('2025-04-01'::date + n)
    )
from generate_series(1, 120) as n;
select record_donation(pg_temp.cid(), 'old', pg_temp.sid('Ada'), 5000, 'card', '2021-05-01');

select build_gift_aid_claim(pg_temp.cid(), '2025-09-30');

select pg_temp.assert_eq(
    (
        select count(*) from gift_aid_claim_line
        where not is_aggregated
    ), 2::bigint,
    'gifts over £20 get a line each'
);
select pg_temp.assert_eq(
    (
        select array_agg(amount_pence order by line_no) from gift_aid_claim_line
        where is_aggregated
    ),
    array[100000, 20000]::bigint [],
    'small gifts pack into aggregated lines of at most £1,000'
);
select pg_temp.assert_eq(
    (
        select gift_aid_donations_pence from gift_aid_claim
        where charity_id = pg_temp.cid()
    ),
    10000 + 2500 + 120000::bigint, 'claim total excludes the gift older than four years'
);
select pg_temp.assert_eq(
    (
        select gift_aid_reclaim_pence from gift_aid_claim
        where charity_id = pg_temp.cid()
    ),
    33125::bigint, 'reclaim is 25p per £1'
);
select pg_temp.assert_eq(
    (
        select sum(l.amount_pence)::bigint from gift_aid_claim_line as l
        inner join gift_aid_claim as c on l.claim_id = c.claim_id
        where c.charity_id = pg_temp.cid()
    ),
    (
        select gift_aid_donations_pence from gift_aid_claim
        where charity_id = pg_temp.cid()
    ),
    'claim lines reconcile to the claim total'
);
select pg_temp.assert_eq(
    (
        select d.gift_aid_status
        from donation as d
        inner join donation_intake as i on d.donation_id = i.donation_id
        where i.idempotency_key = 'old'
    ),
    'eligible', 'the old gift stays eligible but unclaimed'
);

select pg_temp.assert_eq(
    build_gift_aid_claim(pg_temp.cid(), '2025-09-30'), null::bigint,
    'building again finds nothing new: no donation is claimed twice'
);

-- A refund after claiming creates a negative adjustment that the next claim nets off.
select refund_donation(
    (
        select donation_id from donation_intake
        where idempotency_key = 'big-1'
    ), 'donor asked for refund'
);
select pg_temp.assert_eq(
    (
        select amount_pence from gift_aid_adjustment
        where charity_id = pg_temp.cid()
    ), -2500::bigint,
    'refunding a claimed £100 gift owes £25 back'
);
select build_gift_aid_claim(pg_temp.cid(), '2025-10-31');
select pg_temp.assert_eq(
    (
        select adjustments_pence from gift_aid_claim
        where charity_id = pg_temp.cid()
        order by claim_id desc limit 1
    ),
    -2500::bigint, 'the next claim carries the adjustment'
);

-- Small Donations Scheme: anonymous cash up to £30 per gift, capped at £8,000 per tax year.
select record_donation(pg_temp.cid(), 'cash-' || n, null, 3000, 'cash', '2025-11-01')
from generate_series(1, 300) as n;
select build_gift_aid_claim(pg_temp.cid(), '2025-11-30');
select pg_temp.assert_eq(
    (
        select gasds_donations_pence from gift_aid_claim
        where charity_id = pg_temp.cid()
        order by claim_id desc limit 1
    ),
    798000::bigint, 'GASDS stops at the last whole gift under the £8,000 cap'
);
select pg_temp.assert_eq(
    (
        select count(*) from donation
        where charity_id = pg_temp.cid() and gift_aid_status = 'gasds'
    ),
    34::bigint, 'gifts over the cap wait for the next tax year'
);
