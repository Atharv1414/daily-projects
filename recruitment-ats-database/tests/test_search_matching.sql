-- Full-text search and candidate matching.

select pg_temp.assert_eq(
    (select array_agg(full_name order by full_name) from search_candidates('payments switch rust')),
    array['Ada Quillfeather'],
    'web-style search matches all terms, stemmed'
);

select pg_temp.assert_eq(
    (
        select array_agg(full_name order by full_name)
        from search_candidates('rust -firmware', null, null, 1000)
        where full_name in ('Ada Quillfeather', 'Bram Oduya', 'Cleo Varga')
    ),
    array['Ada Quillfeather', 'Bram Oduya'],
    'a minus sign excludes a term'
);

select pg_temp.assert_eq(
    (
        select
            max(rank) filter (where full_name = 'Ada Quillfeather')
            > max(rank) filter (where full_name = 'Bram Oduya')
        from search_candidates('rust', null, null, 1000)
    ),
    true,
    'a headline match (weight A) outranks a CV-only match'
);

select pg_temp.assert_eq(
    (
        select array_agg(full_name || ':' || matched_skill order by full_name)
        from search_candidates('payments', 'FX Languages')
    ),
    array['Ada Quillfeather:FX Rust', 'Bram Oduya:FX Go, FX Rust'],
    'asking for a parent skill finds candidates with any skill beneath it'
);

select pg_temp.assert_eq(
    (select count(*)::integer from search_candidates('payments', 'FX Languages', 55000)),
    1,
    'a salary ceiling filters on expected salary'
);

-- Matching for the fixture requisition: must have 2+ years in FX Languages (weight 3), nice to
-- have 2+ years of FX Kubernetes (weight 1). Cleo has no right to work, so is never matched.
create temporary table t_match as
select
    m.candidate_id,
    m.full_name,
    m.score,
    m.skills_met,
    m.skills_required,
    m.salary_fit,
    m.notice_fit
from match_candidates(pg_temp.fx('req'), 10000) as m
where m.candidate_id in (pg_temp.fx('ada'), pg_temp.fx('bram'), pg_temp.fx('cleo'));

select pg_temp.assert_eq(
    (select array_agg(full_name order by score desc) from t_match),
    array['Ada Quillfeather', 'Bram Oduya'],
    'Ada outranks Bram: his full skills coverage does not make up for salary and notice'
);

select pg_temp.assert_eq(
    (
        select skills_met::text || '/' || skills_required from t_match
        where candidate_id = pg_temp.fx('ada')
    ),
    '1/2',
    'one year of Kubernetes does not meet a two-year requirement'
);

select pg_temp.assert_eq(
    (
        select salary_fit from t_match
        where candidate_id = pg_temp.fx('ada')
    ),
    1.000::numeric,
    'expecting less than the band midpoint is a perfect salary fit'
);

select pg_temp.assert_eq(
    (
        select salary_fit::text || ' ' || notice_fit::text from t_match
        where candidate_id = pg_temp.fx('bram')
    ),
    '0.455 0.000',
    'salary fit falls linearly above the midpoint and 12 weeks notice scores zero'
);

select pg_temp.assert_eq(
    (
        select score from t_match
        where candidate_id = pg_temp.fx('ada')
    ),
    round(60 * 0.75 + 25 + 15, 1),
    'score = 60 x weighted coverage + 25 x salary fit + 15 x notice fit'
);

select submit_application(
    pg_temp.fx('ada'), pg_temp.fx('req'), 'job_board', '{"years_experience": 6}'
);
select pg_temp.assert_eq(
    (
        select count(*)::integer from match_candidates(pg_temp.fx('req'), 10000)
        where candidate_id = pg_temp.fx('ada')
    ),
    0,
    'candidates who already applied are not suggested again'
);

update candidate_skill set years = 1
where candidate_id = pg_temp.fx('bram') and skill_id = pg_temp.fx('sk_go');
select pg_temp.assert_eq(
    (
        select count(*)::integer from match_candidates(pg_temp.fx('req'), 10000)
        where candidate_id = pg_temp.fx('bram')
    ),
    0,
    'missing a must-have (not enough years) rules a candidate out'
);
