-- Interview scheduling, free-slot search and scorecards. Dates are in 2027 so they are in
-- the future whenever the tests run; 2027-03-02 is a Tuesday.

create temporary table t_apps as
select
    submit_application(
        pg_temp.fx('ada'), pg_temp.fx('req'), 'job_board', '{"years_experience": 6}'
    ) as ada,
    submit_application(pg_temp.fx('bram'), pg_temp.fx('req_other'), 'job_board', '{}') as bram;

select pg_temp.assert_raises(
    format(
        $$select schedule_interview(%s, %s, '2027-03-02 10:00 Europe/London', 60)$$,
        (select tt.ada from t_apps as tt), pg_temp.fx('hana')
    ),
    'AT008',
    'only shortlisted candidates can be interviewed'
);

select pg_temp.to_stage((select tt.ada from t_apps as tt), 'shortlisted');
select pg_temp.to_stage((select tt.bram from t_apps as tt), 'shortlisted');

create temporary table t_iv as
select schedule_interview(
    (select tt.ada from t_apps as tt), pg_temp.fx('hana'), '2027-03-02 10:00 Europe/London', 60,
    'technical'
) as id;

select pg_temp.assert_eq(
    (
        select stage from application
        where application_id = (select tt.ada from t_apps as tt)
    ),
    'interview'::application_stage,
    'booking the first interview moves the application to interview'
);

select pg_temp.assert_raises(
    format(
        $$select schedule_interview(%s, %s, '2027-03-06 10:00 Europe/London', 60)$$,
        (select tt.ada from t_apps as tt), pg_temp.fx('hana')
    ),
    'AT005',
    'no interviews on a Saturday'
);

select pg_temp.assert_raises(
    format(
        $$select schedule_interview(%s, %s, '2027-03-02 17:30 Europe/London', 60)$$,
        (select tt.ada from t_apps as tt), pg_temp.fx('ivo')
    ),
    'AT005',
    'an interview may not run past 18:00 UK time'
);

select pg_temp.assert_raises(
    format(
        $$select schedule_interview(%s, %s, '2027-01-01 10:00 Europe/London', 60)$$,
        (select tt.ada from t_apps as tt), pg_temp.fx('ivo')
    ),
    'AT005',
    'no interviews on a bank holiday'
);

select pg_temp.assert_raises(
    format(
        $$select schedule_interview(%s, %s, '2027-03-02 10:30 Europe/London', 30)$$,
        (select tt.bram from t_apps as tt), pg_temp.fx('hana')
    ),
    '23P01',
    'an interviewer cannot be double-booked'
);

select pg_temp.assert_raises(
    format(
        $$select schedule_interview(%s, %s, '2027-03-02 10:45 Europe/London', 30)$$,
        (select tt.ada from t_apps as tt), pg_temp.fx('ivo')
    ),
    '23P01',
    'a candidate cannot be in two interviews at once'
);

create temporary table t_iv2 as
select schedule_interview(
    (select tt.bram from t_apps as tt), pg_temp.fx('hana'), '2027-03-02 11:00 Europe/London', 30
) as id;

select pg_temp.assert_eq(
    (
        select count(*)::integer from interview
        where interview_id = (select tt.id from t_iv2 as tt)
    ),
    1,
    'back-to-back interviews are fine: ranges are half-open'
);

update interview set status = 'cancelled'
where interview_id = (select tt.id from t_iv as tt);
create temporary table t_iv3 as
select schedule_interview(
    (select tt.ada from t_apps as tt), pg_temp.fx('ivo'), '2027-03-02 10:00 Europe/London', 60
) as id;

select pg_temp.assert_eq(
    (
        select count(*)::integer from interview
        where interview_id = (select tt.id from t_iv3 as tt)
    ),
    1,
    'cancelling an interview frees the slot'
);

insert into calendar_block (user_id, during, label)
values (
    pg_temp.fx('hana'),
    tstzrange('2027-03-03 09:00 Europe/London', '2027-03-03 13:00 Europe/London'),
    'leave'
);

select pg_temp.assert_raises(
    format(
        $$select schedule_interview(%s, %s, '2027-03-03 12:00 Europe/London', 60)$$,
        (select tt.bram from t_apps as tt), pg_temp.fx('hana')
    ),
    '23P01',
    'calendar blocks make an interviewer busy'
);

-- On 2027-03-02, Hana has 11:00-11:30 (Bram) and Ivo has 10:00-11:00 (Ada).
select pg_temp.assert_eq(
    (
        select
            array_agg(
                to_char(lower(slot) at time zone 'Europe/London', 'HH24:MI') order by lower(slot)
            )
        from free_slots(array[pg_temp.fx('hana'), pg_temp.fx('ivo')], '2027-03-02', 60, null, 60)
    ),
    array['09:00', '12:00', '13:00', '14:00', '15:00', '16:00'],
    'free_slots finds hours when the whole panel is free'
);

select pg_temp.assert_eq(
    (select count(*)::integer from free_slots(array[pg_temp.fx('hana')], '2027-03-06')),
    0,
    'free_slots offers nothing at the weekend'
);

select pg_temp.assert_eq(
    (
        select min(lower(slot) at time zone 'Europe/London')::time
        from free_slots(array[pg_temp.fx('hana')], '2027-03-03', 60)
    ),
    time '13:00',
    'free_slots skips a morning of leave'
);

select pg_temp.assert_raises(
    format(
        $$insert into scorecard (interview_id, criterion, score)
          select interview_id, 'technical', 3 from interview
          where application_id = %s and status = 'scheduled'$$,
        (select tt.ada from t_apps as tt)
    ),
    'AT008',
    'scores need a completed interview'
);

update interview set status = 'completed'
where application_id = (select tt.ada from t_apps as tt) and status = 'scheduled';
insert into interview (application_id, candidate_id, interviewer_id, slot, kind, status)
values (
    (select tt.ada from t_apps as tt), 0, pg_temp.fx('hana'),
    tstzrange('2027-03-04 10:00 Europe/London', '2027-03-04 11:00 Europe/London'),
    'onsite',
    'completed'
);
insert into scorecard (interview_id, criterion, score)
select
    interview_id,
    'technical' as criterion,
    case when interviewer_id = pg_temp.fx('ivo') then 4 else 1 end as score
from interview
where application_id = (select tt.ada from t_apps as tt) and status = 'completed';

select pg_temp.assert_eq(
    (
        select mean_score::text || ' ' || needs_calibration::text
        from application_scores
        where application_id = (select tt.ada from t_apps as tt)
    ),
    '2.50 true',
    'a 1 and a 4 on the same criterion average 2.5 and flag the panel for calibration'
);
