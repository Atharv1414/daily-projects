-- Six-month fee ownership of an introduction to a client.

select submit_application(
    pg_temp.fx('ada'),
    pg_temp.fx('req'),
    'headhunted',
    '{"years_experience": 6}',
    pg_temp.fx('rae'),
    '2026-11-02 10:00+00'
);

select pg_temp.assert_eq(
    (
        select recruiter_id::text || ' ' || valid::text
        from candidate_ownership
        where candidate_id = pg_temp.fx('ada') and client_id = pg_temp.fx('client')
    ),
    pg_temp.fx('rae')::text || ' [2026-11-02,2027-05-02)',
    'introducing a candidate claims six months of ownership at that client'
);

select pg_temp.assert_raises(
    format(
        $$select submit_application(%s, %s, 'linkedin', '{}', %s, '2026-12-01 10:00+00')$$,
        pg_temp.fx('ada'), pg_temp.fx('req_other'), pg_temp.fx('sol')
    ),
    'AT004',
    'a colleague cannot introduce the same candidate to the same client within six months'
);

create temporary table t_again as
select submit_application(
    pg_temp.fx('ada'), pg_temp.fx('req_other'), 'agency_database', '{}', pg_temp.fx('rae'),
    '2026-12-01 10:00+00'
) as id;

select pg_temp.assert_eq(
    (
        select count(*)::integer from application
        where application_id = (select tt.id from t_again as tt)
    ),
    1,
    'the owning recruiter can introduce them to another role at the client'
);

select pg_temp.assert_eq(
    (
        select count(*)::integer from candidate_ownership
        where candidate_id = pg_temp.fx('ada')
    ),
    1,
    'a second introduction by the owner does not create a second claim'
);

select submit_application(
    pg_temp.fx('bram'), pg_temp.fx('req_other'), 'careers_site', '{}', null, '2026-11-20 09:00+00'
);
select pg_temp.assert_eq(
    (
        select count(*)::integer from candidate_ownership
        where candidate_id = pg_temp.fx('bram')
    ),
    0,
    'direct applications claim no ownership'
);

-- Back-dated claims stop where a later claim starts instead of overlapping it.
insert into candidate_ownership (client_id, candidate_id, recruiter_id, valid)
values (pg_temp.fx('client'), pg_temp.fx('cleo'), pg_temp.fx('sol'), '[2026-12-01,2027-06-01)');
update candidate set right_to_work = true
where candidate_id = pg_temp.fx('cleo');
select submit_application(
    pg_temp.fx('cleo'),
    pg_temp.fx('req'),
    'headhunted',
    '{"years_experience": 4}',
    pg_temp.fx('rae'),
    '2026-10-01 09:00+00'
);
select pg_temp.assert_eq(
    (
        select valid::text from candidate_ownership
        where candidate_id = pg_temp.fx('cleo') and recruiter_id = pg_temp.fx('rae')
    ),
    '[2026-10-01,2026-12-01)',
    'a back-dated introduction is cut short where a later claim begins'
);

select pg_temp.assert_raises(
    format(
        $$insert into candidate_ownership (client_id, candidate_id, recruiter_id, valid)
          values (%s, %s, %s, '[2027-01-01,2027-02-01)')$$,
        pg_temp.fx('client'), pg_temp.fx('cleo'), pg_temp.fx('oti')
    ),
    '23P01',
    'overlapping ownership periods are impossible at the database level'
);
