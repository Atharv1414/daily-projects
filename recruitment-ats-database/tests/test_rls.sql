-- Row-level security, exercised by switching role and acting user inside the transaction.

create temporary table t_apps as
select
    submit_application(
        pg_temp.fx('ada'), pg_temp.fx('req'), 'job_board', '{"years_experience": 6}'
    ) as ada,
    submit_application(
        pg_temp.fx('bram'), pg_temp.fx('req'), 'job_board', '{"years_experience": 5}'
    ) as bram;
select pg_temp.to_stage(ada, 'shortlisted') from t_apps;
grant select on t_apps, fx to ats_recruiter, ats_hiring_manager, ats_reporting;

-- Rae (recruiter, Fixture Team).
select set_config('ats.user_id', pg_temp.fx('rae')::text, true);
set local role ats_recruiter;
select pg_temp.assert_eq(
    (
        select count(*)::integer from requisition
        where client_id = pg_temp.fx('client')
    ),
    1,
    'a recruiter sees only their team''s requisitions'
);
select pg_temp.assert_eq(
    (
        select count(*)::integer from application
        where requisition_id = pg_temp.fx('req')
    ),
    2,
    'a recruiter sees every application on their team''s requisitions'
);
select pg_temp.assert_eq(
    (
        select count(*)::integer from candidate
        where candidate_id = pg_temp.fx('cleo')
    ),
    1,
    'recruiters can search the whole candidate database'
);
select pg_temp.assert_eq(
    (
        select count(*)::integer from requisition
        where requisition_id = pg_temp.fx('req_other')
    ),
    0,
    'another team''s requisition is invisible'
);
reset role;

-- Hana (hiring manager for the fixture requisition).
select set_config('ats.user_id', pg_temp.fx('hana')::text, true);
set local role ats_hiring_manager;
select pg_temp.assert_eq(
    (select array_agg(application_id) from application),
    (select array[ada] from t_apps),
    'a hiring manager sees only shortlisted applications on their own requisitions'
);
select pg_temp.assert_eq(
    (
        select count(*)::integer from candidate
        where candidate_id in (pg_temp.fx('ada'), pg_temp.fx('bram'), pg_temp.fx('cleo'))
    ),
    1,
    'a hiring manager sees only candidates shortlisted for them'
);
select pg_temp.assert_raises(
    'select count(*) from candidate_eo',
    '42501',
    'hiring managers cannot read equal-opportunities answers'
);
reset role;

-- Ivo manages the other requisition, which has no applications.
select set_config('ats.user_id', pg_temp.fx('ivo')::text, true);
set local role ats_hiring_manager;
select pg_temp.assert_eq(
    (select count(*)::integer from application),
    0,
    'a different hiring manager sees none of Hana''s pipeline'
);
reset role;

-- No acting user: nothing is visible.
select set_config('ats.user_id', '', true);
set local role ats_recruiter;
select pg_temp.assert_eq(
    (select count(*)::integer from requisition),
    0,
    'without ats.user_id a session sees no requisitions'
);
reset role;

-- Reporting reads aggregates, never personal data.
set local role ats_reporting;
select pg_temp.assert_eq(
    (select count(*) > 0 from funnel),
    true,
    'reporting can read the funnel'
);
select pg_temp.assert_raises(
    'select count(*) from candidate',
    '42501',
    'reporting cannot read candidates'
);
reset role;
