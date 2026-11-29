-- Direct debit collection queue: scheduling, SKIP LOCKED claiming, retries and mandate outcomes.
insert into mandate (charity_id, supporter_id, reference, amount_pence, collection_day, starts_on)
values
(pg_temp.cid(), pg_temp.sid('Ada'), 'TESTADA001', 1500, 15, '2025-01-01'),
(pg_temp.cid(), pg_temp.sid('Brian'), 'TESTBRIAN01', 1000, 15, '2025-01-01');

-- Take the seeded mandates out of the way so the counts below are about this test only.
update collection_job set state = 'dead'
where state = 'queued';

select pg_temp.assert_eq(
    (
        select count(*)
        from collection_job as j
        inner join mandate as m on j.mandate_id = m.mandate_id
        where m.charity_id = pg_temp.cid()
    ),
    0::bigint, 'no jobs before scheduling'
);
select schedule_collections('2025-10-15');
select schedule_collections('2025-10-15');
select pg_temp.assert_eq(
    (
        select count(*) from collection_job
        where charity_id = pg_temp.cid()
    ), 2::bigint,
    'scheduling the same day twice queues each mandate once'
);
update collection_job set state = 'dead'
where state = 'queued' and charity_id <> pg_temp.cid();

-- Worker A takes one job; worker B, running at the same time, cannot take the same one.
select pg_temp.assert_eq(
    (select count(*) from claim_collection_jobs('worker-a', 1)),
    1::bigint,
    'worker A claims one job'
);
select pg_temp.assert_eq(
    (select count(*) from claim_collection_jobs('worker-b', 10)), 1::bigint,
    'worker B gets only the job A does not hold'
);
select pg_temp.assert_eq(
    (
        select count(distinct locked_by) from collection_job
        where state = 'running'
    ), 2::bigint,
    'each job has exactly one owner'
);

-- A paid collection becomes a direct debit donation.
select complete_collection_job(
    (
        select j.job_id
        from collection_job as j
        inner join mandate as m on j.mandate_id = m.mandate_id
        where m.reference = 'TESTADA001'
    ),
    (
        select j.locked_by
        from collection_job as j
        inner join mandate as m on j.mandate_id = m.mandate_id
        where m.reference = 'TESTADA001'
    ),
    true
);
select pg_temp.assert_eq(
    (
        select amount_pence from donation
        where charity_id = pg_temp.cid() and method = 'direct_debit'
    ),
    1500::bigint, 'a paid collection records the donation'
);

-- The other worker must not complete a job it no longer holds.
select pg_temp.assert_raises(
    format(
        'select complete_collection_job(%s, %L, true)',
        (
            select j.job_id
            from collection_job as j
            inner join mandate as m on j.mandate_id = m.mandate_id
            where m.reference = 'TESTBRIAN01'
        ),
        'someone-else'
    ),
    '55000', 'a worker cannot complete a job held by another'
);

-- "Refer to payer" retries with back-off; after the last attempt the job dies.
select pg_temp.assert_eq(
    complete_collection_job(
        (
            select j.job_id
            from collection_job as j
            inner join mandate as m on j.mandate_id = m.mandate_id
            where m.reference = 'TESTBRIAN01'
        ),
        (
            select j.locked_by
            from collection_job as j
            inner join mandate as m on j.mandate_id = m.mandate_id
            where m.reference = 'TESTBRIAN01'
        ),
        false, '0'
    ),
    'retry', 'ARUDD 0 schedules a retry'
);
select pg_temp.assert_eq(
    (
        select run_after - now() from collection_job
        where charity_id = pg_temp.cid() and state = 'queued'
    ),
    interval '1 day', 'first retry waits one day'
);

-- Lease expiry: a worker that took the job and vanished does not keep it.
update collection_job set run_after = now() - interval '1 minute'
where charity_id = pg_temp.cid() and state = 'queued';
select claim_collection_jobs('worker-c', 1);
update collection_job set locked_at = now() - interval '2 hours'
where locked_by = 'worker-c';
select pg_temp.assert_eq(requeue_stale_jobs(interval '30 minutes'), 1, 'stale lease is requeued');

-- "Payer deceased" cancels the mandate and flags the supporter, so nobody phones the family.
select claim_collection_jobs('worker-d', 1);
select pg_temp.assert_eq(
    complete_collection_job(
        (
            select job_id from collection_job
            where locked_by = 'worker-d'
        ), 'worker-d', false, '2'
    ),
    'dead', 'ARUDD 2 is final'
);
select pg_temp.assert_eq(
    (
        select status from mandate
        where reference = 'TESTBRIAN01'
    ), 'cancelled', 'mandate cancelled'
);
select pg_temp.assert_eq(
    (
        select is_deceased from supporter
        where supporter_id = pg_temp.sid('Brian')
    ), true,
    'supporter flagged as deceased'
);
