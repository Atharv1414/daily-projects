-- Offers, placements, fees and rebates. Fixture requisition: £50k-£60k, one opening, 20% fee.

update candidate set right_to_work = true
where candidate_id = pg_temp.fx('cleo');

create temporary table t_apps as
select
    submit_application(
        pg_temp.fx('ada'),
        pg_temp.fx('req'),
        'headhunted',
        '{"years_experience": 6}',
        pg_temp.fx('sol')
    ) as ada,
    submit_application(
        pg_temp.fx('bram'), pg_temp.fx('req'), 'job_board', '{"years_experience": 4}'
    ) as bram,
    submit_application(
        pg_temp.fx('cleo'), pg_temp.fx('req'), 'job_board', '{"years_experience": 3}'
    ) as cleo;

select pg_temp.assert_raises(
    format(
        $$select extend_offer(%s, 55000, current_date + 30)$$, (select tt.ada from t_apps as tt)
    ),
    'AT008',
    'offers need an interviewed candidate'
);

select pg_temp.to_stage(ada, 'interview') from t_apps;
select pg_temp.to_stage(bram, 'interview') from t_apps;
select pg_temp.to_stage(cleo, 'shortlisted') from t_apps;

select pg_temp.assert_raises(
    format(
        $$select extend_offer(%s, 70000, current_date + 30)$$, (select tt.ada from t_apps as tt)
    ),
    '22003',
    'an offer more than 10% above the band is refused'
);

select pg_temp.assert_raises(
    format($$select extend_offer(%s, 55000, current_date - 1)$$, (select tt.ada from t_apps as tt)),
    '22008',
    'an offer cannot start in the past'
);

create temporary table t_offer as
select
    extend_offer((select tt.ada from t_apps as tt), 58000, current_date + 30, 5) as ada,
    extend_offer((select tt.bram from t_apps as tt), 60000, current_date + 45, 5) as bram;

select pg_temp.assert_eq(
    (
        select stage from application
        where application_id = (select tt.ada from t_apps as tt)
    ),
    'offer'::application_stage,
    'extending an offer moves the application to offer'
);

select pg_temp.assert_raises(
    format(
        $$insert into offer (application_id, base_salary, start_date, extended_at, expires_at)
          values (%s, 59000, current_date + 30, now(), now() + interval '1 day')$$,
        (select tt.ada from t_apps as tt)
    ),
    '23505',
    'only one live offer per application'
);

select pg_temp.assert_raises(
    format(
        $$select accept_offer(%s, clock_timestamp() + interval '6 days')$$,
        (select tt.ada from t_offer as tt)
    ),
    'AT007',
    'an offer cannot be accepted after it expires'
);

create temporary table t_placement as
select accept_offer((select tt.ada from t_offer as tt)) as id;

select pg_temp.assert_eq(
    (
        select fee from placement
        where placement_id = (select tt.id from t_placement as tt)
    ),
    11600.00::numeric(10, 2),
    'the fee is 20% of first-year base salary'
);

select pg_temp.assert_eq(
    (
        select credited_to from placement
        where placement_id = (select tt.id from t_placement as tt)
    ),
    pg_temp.fx('sol'),
    'the fee is credited to the recruiter who owns the introduction, not the requisition owner'
);

select pg_temp.assert_eq(
    (
        select status::text || ' ' || filled from requisition
        where requisition_id = pg_temp.fx('req')
    ),
    'filled 1',
    'the last opening filled closes the requisition'
);

select pg_temp.assert_eq(
    (
        select status from offer
        where offer_id = (select tt.bram from t_offer as tt)
    ),
    'withdrawn'::offer_status,
    'other live offers are withdrawn when the role is filled'
);

select pg_temp.assert_eq(
    (
        select string_agg(distinct stage::text || ':' || rejection_reason, ',')
        from application
        where application_id in (
            (select tt.bram from t_apps as tt), (select tt.cleo from t_apps as tt)
        )
    ),
    'rejected:position filled',
    'everyone else still in the pipeline is told the position is filled'
);

select pg_temp.assert_raises(
    format($$select accept_offer(%s)$$, (select tt.bram from t_offer as tt)),
    'AT007',
    'a withdrawn offer cannot be accepted'
);

select pg_temp.assert_eq(
    (
        select stage from application
        where application_id = (select tt.ada from t_apps as tt)
    ),
    'hired'::application_stage,
    'the accepted candidate is hired'
);

-- Rebates: 100% under 4 weeks, 50% under 8, 25% under 12, then nothing.
select pg_temp.assert_eq(
    array[
        rebate_rate('2027-01-04', '2027-01-20'), rebate_rate('2027-01-04', '2027-02-10'),
        rebate_rate('2027-01-04', '2027-03-20'), rebate_rate('2027-01-04', '2027-06-01')
    ],
    array[1.00, 0.50, 0.25, 0]::numeric [],
    'rebate tiers follow the terms of business'
);

select pg_temp.assert_eq(
    record_leaver((select tt.id from t_placement as tt), current_date + 30 + 40),
    5800.00::numeric,
    'leaving in week 6 refunds half the fee'
);

select pg_temp.assert_raises(
    format($$select record_leaver(%s, current_date + 100)$$, (select tt.id from t_placement as tt)),
    'P0002',
    'a leaver is recorded once'
);

-- Offers on another requisition: declined and expired.
update requisition set openings = 2
where requisition_id = pg_temp.fx('req_other');
create temporary table t_other as
select
    submit_application(pg_temp.fx('bram'), pg_temp.fx('req_other'), 'job_board', '{}') as bram,
    submit_application(pg_temp.fx('cleo'), pg_temp.fx('req_other'), 'job_board', '{}') as cleo;
select pg_temp.to_stage(bram, 'interview') from t_other;
select pg_temp.to_stage(cleo, 'interview') from t_other;
select decline_offer(extend_offer((select tt.bram from t_other as tt), 45000, current_date + 20));
select pg_temp.assert_eq(
    (
        select stage::text from application
        where application_id = (select tt.bram from t_other as tt)
    ),
    'withdrawn',
    'declining an offer withdraws the application'
);

select extend_offer((select tt.cleo from t_other as tt), 45000, current_date + 20, 2);
select pg_temp.assert_eq(
    expire_offers(clock_timestamp() + interval '3 days'),
    1,
    'expire_offers expires overdue offers'
);
select pg_temp.assert_eq(
    (
        select stage::text from application
        where application_id = (select tt.cleo from t_other as tt)
    ),
    'withdrawn',
    'an expired offer withdraws the application'
);
