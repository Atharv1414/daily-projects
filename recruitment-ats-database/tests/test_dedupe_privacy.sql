-- Duplicate detection, merging, retention and anonymisation.

-- Ada registers again with her phone in another format, a typo in her name and a new email.
insert into candidate (full_name, email, phone, postcode_area, right_to_work, expected_salary)
values ('Ada Quilfeather', 'ada.q@outlook.com', '+44 (0)7700 900111', 'LS', true, 52000);
insert into fx select
    'ada2' as key,
    candidate_id
from candidate
where email = 'ada.q@outlook.com';

select pg_temp.assert_eq(
    normalise_uk_phone('+44 (0)7700 900111'), '+447700900111',
    'the "(0)" people write after +44 is dropped'
);

select pg_temp.assert_eq(
    (
        select reason from find_duplicate_candidates()
        where keep_id = pg_temp.fx('ada') and duplicate_id = pg_temp.fx('ada2')
    ),
    'same phone',
    'the same phone in different formats marks a duplicate'
);

update candidate set phone = null
where candidate_id = pg_temp.fx('ada2');
select pg_temp.assert_eq(
    (
        select reason || ' ' || (name_similarity > 0.6)::text from find_duplicate_candidates()
        where keep_id = pg_temp.fx('ada') and duplicate_id = pg_temp.fx('ada2')
    ),
    'similar name, same area and expectations true',
    'a one-letter name typo in the same postcode area is found by trigram similarity'
);

insert into candidate_skill (candidate_id, skill_id, years) values
(pg_temp.fx('ada2'), pg_temp.fx('sk_rust'), 7),
(pg_temp.fx('ada2'), pg_temp.fx('sk_go'), 2);
create temporary table t_dup_app as
select submit_application(pg_temp.fx('ada2'), pg_temp.fx('req_other'), 'job_board', '{}') as id;

select pg_temp.assert_eq(
    merge_candidates(pg_temp.fx('ada'), pg_temp.fx('ada2')),
    1,
    'merging moves the duplicate''s applications'
);

select pg_temp.assert_eq(
    (
        select array_agg(s.name || '=' || cs.years order by s.name)
        from candidate_skill as cs inner join skill as s on cs.skill_id = s.skill_id
        where cs.candidate_id = pg_temp.fx('ada')
    ),
    array['FX Go=2.0', 'FX Kubernetes=1.0', 'FX Rust=7.0'],
    'skills are combined, keeping the higher years'
);

select pg_temp.assert_eq(
    (
        select candidate_id from application
        where application_id = (select tt.id from t_dup_app as tt)
    ),
    pg_temp.fx('ada'),
    'the moved application now belongs to the kept record'
);

select pg_temp.assert_eq(
    (
        select merged_into from candidate
        where candidate_id = pg_temp.fx('ada2')
    ),
    pg_temp.fx('ada'),
    'the duplicate points at the record it was merged into'
);

select pg_temp.assert_raises(
    format(
        $$select submit_application(%s, %s, 'job_board')$$, pg_temp.fx('ada2'), pg_temp.fx('req')
    ),
    'AT003',
    'a merged record cannot apply for anything'
);

select pg_temp.assert_raises(
    format($$select merge_candidates(%s, %s)$$, pg_temp.fx('bram'), pg_temp.fx('bram')),
    '22023',
    'a candidate cannot be merged into itself'
);

select submit_application(pg_temp.fx('bram'), pg_temp.fx('req_other'), 'job_board', '{}');
select pg_temp.assert_raises(
    format($$select merge_candidates(%s, %s)$$, pg_temp.fx('ada'), pg_temp.fx('bram')),
    '23505',
    'two records in the same pipeline are not merged automatically'
);

-- Retention: Bram's date has passed but he has a live application; Cleo's has passed and she
-- has none.
update candidate set retain_until = '2025-01-01'
where candidate_id in (pg_temp.fx('bram'), pg_temp.fx('cleo'));
insert into candidate_eo (candidate_id, gender) values (pg_temp.fx('cleo'), 'woman');

select pg_temp.assert_eq(
    (
        select count(*)::integer from candidate
        where retain_until < '2026-01-01' and anonymised_at is null
    ) >= 2,
    true,
    'both fixture candidates are past their retention date'
);

create temporary table t_swept as select retention_sweep('2026-01-01') as n;

select pg_temp.assert_eq(
    (
        select
            full_name || ' / ' || coalesce(email, 'no email') || ' / '
            || coalesce(cv_text, 'no cv')
        from candidate
        where candidate_id = pg_temp.fx('cleo')
    ),
    'Anonymised candidate ' || pg_temp.fx('cleo') || ' / no email / no cv',
    'an expired candidate with no live application is anonymised'
);

select pg_temp.assert_eq(
    (
        select anonymised_at is null from candidate
        where candidate_id = pg_temp.fx('bram')
    ),
    true,
    'a candidate with a live application is kept'
);

select pg_temp.assert_eq(
    (
        select count(*)::integer from candidate_eo
        where candidate_id = pg_temp.fx('cleo')
    ),
    0,
    'equal-opportunities answers are deleted on anonymisation'
);

select pg_temp.assert_eq(
    (
        select count(*)::integer from data_protection_log
        where candidate_id = pg_temp.fx('cleo')
    ),
    1,
    'each anonymisation is logged'
);

select pg_temp.assert_eq(
    retention_sweep('2026-01-01'), 0, 'the sweep is idempotent'
);
