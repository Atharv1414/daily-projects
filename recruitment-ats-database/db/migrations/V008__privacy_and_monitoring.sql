-- UK GDPR retention and equal-opportunities monitoring.

-- Equal-opportunities answers are special category data under UK GDPR. They live in their
-- own table that no application role can read; reporting sees only the suppressed view below.
create table candidate_eo (
    candidate_id bigint primary key references candidate (candidate_id) on delete cascade,
    gender text check (gender in ('woman', 'man', 'non_binary', 'prefer_not_to_say')),
    ethnicity_group text check (ethnicity_group in (
        'asian', 'black', 'mixed', 'white', 'other', 'prefer_not_to_say'
    )),
    disability boolean,
    age_band text check (age_band in ('16-24', '25-34', '35-44', '45-54', '55-64', '65+'))
);

create table data_protection_log (
    logged_at timestamptz not null default now(),
    action text not null,
    candidate_id bigint not null,
    detail text
);

-- Anonymises candidates whose retention date has passed and who have no live application.
-- Pipeline history, sources and placements stay (they hold no personal data once the
-- candidate row is anonymised), so funnel and fee reporting keep working.
create function retention_sweep(p_as_of date default current_date) returns integer
language plpgsql
as $$
declare
    v_ids bigint [];
begin
    select coalesce(array_agg(c.candidate_id order by c.candidate_id), '{}')
    into v_ids
    from candidate as c
    where
        c.retain_until < p_as_of
        and c.anonymised_at is null
        and not exists (
            select 1 from application as a
            where
                a.candidate_id = c.candidate_id
                and a.stage not in ('hired', 'rejected', 'withdrawn')
        );

    update candidate
    set
        full_name = 'Anonymised candidate ' || candidate_id,
        email = null,
        phone = null,
        headline = null,
        cv_text = null,
        anonymised_at = now()
    where candidate_id = any(v_ids);

    update application set answers = '{}'::jsonb where candidate_id = any(v_ids);
    delete from candidate_eo where candidate_id = any(v_ids);
    delete from interview_note where candidate_id = any(v_ids);

    insert into data_protection_log (action, candidate_id, detail)
    select 'anonymised', id, 'retention date passed'
    from unnest(v_ids) as id;

    return cardinality(v_ids);
end;
$$;

-- Free-text interview notes are personal data too, kept separately from scores.
create table interview_note (
    note_id bigint generated always as identity primary key,
    candidate_id bigint not null references candidate (candidate_id),
    interview_id bigint references interview (interview_id),
    body text not null,
    created_at timestamptz not null default now()
);

-- Shortlisting rates by group for each client, with:
--  * small-number suppression: any group with fewer than 5 applicants shows no numbers;
--  * the adverse impact ratio (group rate / best group rate). Below 0.8 is the "four-fifths
--    rule" warning sign that a screening step may be indirectly discriminatory;
--  * a two-proportion z-test of the group against everyone else at the client, because with
--    small groups a low ratio can be chance. A finding needs both: below four-fifths and
--    p < 0.05.
create view eo_shortlisting as
with reached as (
    select
        r.client_id,
        coalesce(eo.gender, 'not_given') as gender,
        exists(
            select 1 from application_stage_history as h
            where h.application_id = a.application_id and h.stage = 'shortlisted'
        ) as shortlisted
    from application as a
    inner join requisition as r on a.requisition_id = r.requisition_id
    left join candidate_eo as eo on a.candidate_id = eo.candidate_id
),

rates as (
    select
        client_id,
        gender,
        count(*) as applicants,
        count(*) filter (where shortlisted) as shortlisted,
        count(*) filter (where shortlisted)::numeric / count(*) as rate
    from reached
    group by client_id, gender
),

ratios as (
    select
        r.*,
        r.rate / nullif(max(r.rate) filter (where r.applicants >= 5) over w, 0) as impact_ratio,
        -- Two-proportion z statistic: this group against everyone else at the client. (Testing
        -- against the best group instead would pick the luckiest group as the yardstick and
        -- raise false alarms.)
        (
            r.rate - (sum(r.shortlisted) over w - r.shortlisted)::numeric
            / nullif(sum(r.applicants) over w - r.applicants, 0)
        ) / nullif(sqrt(
            (sum(r.shortlisted) over w)::numeric / sum(r.applicants) over w
            * (1 - (sum(r.shortlisted) over w)::numeric / sum(r.applicants) over w)
            * (1.0 / r.applicants + 1.0 / nullif(sum(r.applicants) over w - r.applicants, 0))
        ), 0) as z
    from rates as r
    window w as (partition by r.client_id)
)

select
    c.name as client,
    r.gender,
    case when r.applicants >= 5 then r.applicants end as applicants,
    case when r.applicants >= 5 then r.shortlisted end as shortlisted,
    case when r.applicants >= 5 then round(100 * r.rate, 1) end as shortlist_rate_pct,
    case when r.applicants >= 5 then round(r.impact_ratio, 2) end as adverse_impact_ratio,
    case when r.applicants >= 5 then round(r.z::numeric, 2) end as z_vs_rest,
    -- Two-sided p-value from the normal distribution (erfc is built in from PostgreSQL 16).
    case when r.applicants >= 5 then round(erfc(abs(r.z) / sqrt(2))::numeric, 4) end as p_value,
    coalesce(r.applicants >= 5 and r.impact_ratio < 0.8, false) as below_four_fifths,
    coalesce(
        r.applicants >= 5 and r.impact_ratio < 0.8 and erfc(abs(r.z) / sqrt(2)) < 0.05, false
    ) as adverse_impact_flag,
    r.applicants < 5 as suppressed
from ratios as r
inner join client as c on r.client_id = c.client_id;
