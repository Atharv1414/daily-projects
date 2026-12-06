-- Candidate search, candidate-to-requisition matching, duplicate detection and merging.

create index candidate_search_idx on candidate using gin (search_doc);
create index candidate_name_trgm_idx on candidate using gin (full_name gin_trgm_ops);

-- Free-text search over headline and CV ("python -django", "\"data engineer\" or analyst"),
-- optionally requiring a skill or anything beneath it in the taxonomy.
create function search_candidates(
    p_query text,
    p_skill text default null,
    p_max_salary integer default null,
    p_limit integer default 20
) returns table (
    candidate_id bigint,
    full_name text,
    headline text,
    rank real,
    matched_skill text
)
language sql
stable
as $$
    with q as (
        select websearch_to_tsquery('english', p_query) as query
    ),

    wanted as (
        select sc.descendant_id as skill_id
        from skill as s
        inner join skill_closure as sc on s.skill_id = sc.ancestor_id
        where lower(s.name) = lower(p_skill)
    )

    select
        c.candidate_id,
        c.full_name,
        c.headline,
        ts_rank_cd(c.search_doc, q.query, 32) as rank,
        (
            select string_agg(s.name, ', ' order by cs.years desc)
            from candidate_skill as cs
            inner join skill as s on cs.skill_id = s.skill_id
            where cs.candidate_id = c.candidate_id and cs.skill_id in (select w.skill_id from wanted as w)
        ) as matched_skill
    from candidate as c
    cross join q
    where
        c.search_doc @@ q.query
        and c.anonymised_at is null
        and c.merged_into is null
        and (p_max_salary is null or c.expected_salary <= p_max_salary)
        and (
            p_skill is null
            or exists (
                select 1 from candidate_skill as cs
                where cs.candidate_id = c.candidate_id and cs.skill_id in (select w.skill_id from wanted as w)
            )
        )
    order by rank desc, c.candidate_id
    limit p_limit;
$$;

-- Ranks candidates for a requisition. A requirement is met by the required skill or any
-- skill beneath it, with enough years. Candidates missing a must-have are left out.
-- Score (0-100) = 60 x weighted skill coverage + 25 x salary fit + 15 x notice fit.
create function match_candidates(
    p_requisition_id bigint,
    p_limit integer default 25
) returns table (
    candidate_id bigint,
    full_name text,
    score numeric,
    skills_met integer,
    skills_required integer,
    salary_fit numeric,
    notice_fit numeric,
    location_match boolean
)
language sql
stable
as $$
    with req as (
        select * from requisition where requisition_id = p_requisition_id
    ),

    needs as (
        select
            rs.skill_id,
            rs.must_have,
            rs.min_years,
            rs.weight
        from requisition_skill as rs
        where rs.requisition_id = p_requisition_id
    ),

    -- For each candidate and requirement: best years in the required skill or beneath it.
    coverage as (
        select
            cs.candidate_id,
            n.skill_id,
            n.must_have,
            n.weight,
            max(cs.years) >= n.min_years as met
        from needs as n
        inner join skill_closure as sc on n.skill_id = sc.ancestor_id
        inner join candidate_skill as cs on sc.descendant_id = cs.skill_id
        group by cs.candidate_id, n.skill_id, n.must_have, n.weight, n.min_years
    ),

    per_candidate as (
        select
            cv.candidate_id,
            count(*) filter (where cv.met) as skills_met,
            sum(cv.weight) filter (where cv.met)::numeric as weight_met,
            count(*) filter (where cv.must_have and cv.met) as musts_met
        from coverage as cv
        group by cv.candidate_id
    ),

    totals as (
        select
            count(*) as skills_required,
            greatest(sum(weight), 1)::numeric as weight_total,
            count(*) filter (where must_have) as musts
        from needs
    ),

    scored as (
        select
            c.candidate_id,
            c.full_name,
            pc.skills_met::integer as skills_met,
            t.skills_required::integer as skills_required,
            pc.weight_met / t.weight_total as coverage,
            -- 1 at or below the midpoint, falling to 0 at 10% over the top of the band.
            round(greatest(0, least(1,
                1 - (coalesce(c.expected_salary, r.salary_mid) - r.salary_mid)::numeric
                / greatest(r.salary_max * 1.10 - r.salary_mid, 1)
            )), 3) as salary_fit,
            -- 1 for up to 4 weeks' notice, 0 at 12 weeks or more.
            round(greatest(0, least(1, (12 - c.notice_weeks) / 8.0)), 3) as notice_fit,
            r.remote_ok or c.postcode_area = r.postcode_area as location_match
        from per_candidate as pc
        inner join candidate as c on pc.candidate_id = c.candidate_id
        cross join totals as t
        cross join req as r
        where
            pc.musts_met = t.musts
            and c.anonymised_at is null
            and c.merged_into is null
            and c.right_to_work
            and not exists (
                select 1 from application as a
                where a.candidate_id = c.candidate_id and a.requisition_id = p_requisition_id
            )
    )

    select
        candidate_id,
        full_name,
        round(60 * coverage + 25 * salary_fit + 15 * notice_fit, 1) as score,
        skills_met,
        skills_required,
        salary_fit,
        notice_fit,
        location_match
    from scored
    order by score desc, location_match desc, candidate_id
    limit p_limit;
$$;

-- Likely duplicates among live candidates, for a person to review:
--   * the same normalised phone number (strong evidence on its own);
--   * a very similar name in the same postcode area with the same salary expectation and
--     notice period. Name and area alone are not enough: common names collide in big cities.
-- The name comparison uses the trigram index through the % operator.
create function find_duplicate_candidates(p_name_similarity real default 0.6)
returns table (
    keep_id bigint,
    duplicate_id bigint,
    reason text,
    name_similarity real
)
language plpgsql
stable
as $$
begin
    perform set_config('pg_trgm.similarity_threshold', p_name_similarity::text, true);
    return query
    select
        a.candidate_id,
        b.candidate_id,
        case
            when a.phone_norm = b.phone_norm then 'same phone'
            else 'similar name, same area and expectations'
        end,
        similarity(a.full_name, b.full_name)
    from candidate as a
    inner join candidate as b
        on
            a.candidate_id < b.candidate_id
            and (
                a.phone_norm = b.phone_norm
                or (
                    a.full_name % b.full_name
                    and a.postcode_area = b.postcode_area
                    and a.expected_salary = b.expected_salary
                    and a.notice_weeks = b.notice_weeks
                )
            )
    where
        a.merged_into is null and b.merged_into is null
        and a.anonymised_at is null and b.anonymised_at is null
    order by 1, 2;
end;
$$;

create table candidate_merge_log (
    merged_at timestamptz not null default now(),
    kept_id bigint not null references candidate (candidate_id),
    merged_id bigint not null references candidate (candidate_id),
    merged_by bigint references app_user (user_id),
    applications_moved integer not null,
    skills_moved integer not null
);

-- Merges p_drop into p_keep. Applications, interviews, ownership and skills move across
-- (keeping the higher years for shared skills). If both applied to the same requisition the
-- merge stops: a person cannot be in two places in one pipeline, and a human must decide.
create function merge_candidates(p_keep bigint, p_drop bigint) returns integer
language plpgsql
as $$
declare
    v_apps integer;
    v_skills integer;
begin
    if p_keep = p_drop then
        raise exception 'cannot merge a candidate into itself' using errcode = '22023';
    end if;
    -- Lock both rows in id order to avoid deadlocks with a concurrent opposite merge.
    perform 1 from candidate where candidate_id in (p_keep, p_drop) order by candidate_id for update;
    if (
        select count(*) from candidate
        where candidate_id in (p_keep, p_drop) and merged_into is null and anonymised_at is null
    ) <> 2 then
        raise exception 'both candidates must exist and be live' using errcode = 'AT003';
    end if;
    if exists (
        select 1 from application as a
        inner join application as b on a.requisition_id = b.requisition_id
        where a.candidate_id = p_keep and b.candidate_id = p_drop
    ) then
        raise exception 'both records applied to the same requisition; resolve by hand'
            using errcode = '23505';
    end if;

    insert into candidate_skill (candidate_id, skill_id, years)
    select p_keep, skill_id, years from candidate_skill where candidate_id = p_drop
    on conflict (candidate_id, skill_id)
    do update set years = greatest(candidate_skill.years, excluded.years);
    get diagnostics v_skills = row_count;
    delete from candidate_skill where candidate_id = p_drop;

    update application set candidate_id = p_keep where candidate_id = p_drop;
    get diagnostics v_apps = row_count;
    update interview set candidate_id = p_keep where candidate_id = p_drop;
    update placement set candidate_id = p_keep where candidate_id = p_drop;
    -- Where both records were already owned at a client, the kept record's claim stands.
    delete from candidate_ownership as d
    where
        d.candidate_id = p_drop
        and exists (
            select 1 from candidate_ownership as k
            where k.candidate_id = p_keep and k.client_id = d.client_id and k.valid && d.valid
        );
    update candidate_ownership set candidate_id = p_keep where candidate_id = p_drop;

    update candidate as k
    set
        retain_until = greatest(k.retain_until, d.retain_until),
        phone = coalesce(k.phone, d.phone),
        cv_text = coalesce(k.cv_text, d.cv_text),
        headline = coalesce(k.headline, d.headline)
    from candidate as d
    where k.candidate_id = p_keep and d.candidate_id = p_drop;

    update candidate set merged_into = p_keep where candidate_id = p_drop;

    insert into candidate_merge_log (kept_id, merged_id, merged_by, applications_moved, skills_moved)
    values (p_keep, p_drop, current_app_user(), v_apps, v_skills);
    return v_apps;
end;
$$;
