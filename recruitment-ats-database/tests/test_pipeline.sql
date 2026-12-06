-- The hiring pipeline state machine and its history.

create temporary table t_app as
select submit_application(
    pg_temp.fx('ada'), pg_temp.fx('req'), 'job_board', '{"years_experience": 6}'
) as id;

select pg_temp.assert_eq(
    (
        select stage from application
        where application_id = (select tt.id from t_app as tt)
    ),
    'applied'::application_stage,
    'a qualifying application starts in applied'
);

create temporary table t_bram as
select
    submit_application(
        pg_temp.fx('bram'), pg_temp.fx('req'), 'job_board', '{"years_experience": 1}'
    ) as id;

select pg_temp.assert_eq(
    (
        select stage::text || ' / ' || rejection_reason
        from application
        where application_id = (select tt.id from t_bram as tt)
    ),
    'rejected / knock-out: years_experience',
    'failing a knock-out question rejects at once and says why'
);

create temporary table t_cleo as
select
    submit_application(
        pg_temp.fx('cleo'), pg_temp.fx('req'), 'careers_site', '{"years_experience": 4}'
    ) as id;

select pg_temp.assert_eq(
    (
        select rejection_reason
        from application
        where application_id = (select tt.id from t_cleo as tt)
    ),
    'knock-out: right_to_work',
    'no right to work in the UK is a knock-out'
);

select pg_temp.assert_raises(
    format(
        $$select submit_application(%s, %s, 'job_board')$$, pg_temp.fx('ada'), pg_temp.fx('req')
    ),
    '23505',
    'a candidate applies to a requisition once'
);

update requisition set status = 'on_hold'
where requisition_id = pg_temp.fx('req_other');
select pg_temp.assert_raises(
    format(
        $$select submit_application(%s, %s, 'job_board')$$,
        pg_temp.fx('ada'),
        pg_temp.fx('req_other')
    ),
    'AT002',
    'requisitions on hold take no applications'
);

select pg_temp.assert_raises(
    format($$select move_application(%s, 'offer')$$, (select tt.id from t_app as tt)),
    'AT001',
    'applied cannot jump straight to offer'
);

select pg_temp.assert_raises(
    format(
        $$update application set stage = 'screening' where application_id = %s$$,
        (select tt.id from t_app as tt)
    ),
    'AT001',
    'the stage column cannot be updated directly'
);

select pg_temp.assert_raises(
    format($$select move_application(%s, 'rejected', '  ')$$, (select tt.id from t_app as tt)),
    '23514',
    'a rejection needs a reason'
);

select pg_temp.assert_raises(
    format(
        $$select move_application(%s, 'screening', null, '2020-01-01')$$,
        (select tt.id from t_app as tt)
    ),
    '22008',
    'a stage change cannot be back-dated before the current stage began'
);

select pg_temp.to_stage((select tt.id from t_app as tt), 'interview');

select pg_temp.assert_raises(
    format($$select move_application(%s, 'offer')$$, (select tt.id from t_app as tt)),
    'AT001',
    'interview to offer is system-only (it happens through extend_offer)'
);

select pg_temp.assert_eq(
    (
        select array_agg(stage order by lower(during))
        from application_stage_history
        where application_id = (select tt.id from t_app as tt)
    ),
    array['applied', 'screening', 'shortlisted', 'interview']::application_stage [],
    'history records every stage in order'
);

select pg_temp.assert_eq(
    (
        select count(*)::integer from application_stage_history
        where application_id = (select tt.id from t_app as tt) and upper_inf(during)
    ),
    1,
    'exactly one history row is open'
);

select pg_temp.assert_eq(
    (
        select bool_and(next_lower = upper(during))
        from (
            select
                during,
                lead(lower(during)) over (order by lower(during)) as next_lower
            from application_stage_history
            where application_id = (select tt.id from t_app as tt)
        ) as h
        where next_lower is not null
    ),
    true,
    'stage periods are contiguous: each ends exactly when the next begins'
);

select pg_temp.assert_raises(
    format(
        $$insert into application_stage_history (application_id, stage, during)
          values (%s, 'offer', tstzrange(now() - interval '1 hour', null))$$,
        (select tt.id from t_app as tt)
    ),
    '23P01',
    'the exclusion constraint stops overlapping stage periods'
);

select move_application((select tt.id from t_app as tt), 'rejected', 'salary expectations');
select move_application((select tt.id from t_app as tt), 'shortlisted', 'first choice declined');
select pg_temp.assert_eq(
    (
        select stage::text || coalesce(rejection_reason, '-') from application
        where application_id = (select tt.id from t_app as tt)
    ),
    'shortlisted-',
    'a rejected candidate can be reinstated to the shortlist, clearing the reason'
);
