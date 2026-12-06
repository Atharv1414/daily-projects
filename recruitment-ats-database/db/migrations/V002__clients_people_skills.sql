-- Clients, internal users, candidates and the skills taxonomy.

create table client (
    client_id bigint generated always as identity primary key,
    name text not null unique check (length(trim(name)) > 0),
    sector text not null,
    -- Standard permanent placement fee as a percentage of first-year base salary.
    fee_percent numeric(4, 2) not null default 18.00 check (fee_percent between 5 and 35),
    created_at timestamptz not null default now()
);

create table team (
    team_id bigint generated always as identity primary key,
    name text not null unique
);

-- Recruiters and team leads belong to a team; hiring managers belong to a client.
create table app_user (
    user_id bigint generated always as identity primary key,
    full_name text not null,
    email text not null unique,
    role user_role not null,
    team_id bigint references team (team_id),
    client_id bigint references client (client_id),
    active boolean not null default true,
    constraint app_user_affiliation check (
        (role in ('recruiter', 'team_lead') and team_id is not null and client_id is null)
        or (role = 'hiring_manager' and client_id is not null and team_id is null)
        or (role = 'admin' and client_id is null)
    )
);

create table candidate (
    candidate_id bigint generated always as identity primary key,
    full_name text not null check (length(trim(full_name)) > 1),
    email text,
    phone text,
    email_norm text generated always as (normalise_email(email)) stored,
    phone_norm text generated always as (normalise_uk_phone(phone)) stored,
    postcode_area text check (postcode_area ~ '^[A-Z]{1,2}$'),
    headline text,
    cv_text text,
    right_to_work boolean not null default false,
    -- Salary expectation in whole pounds per year.
    expected_salary integer check (expected_salary between 10000 and 500000),
    notice_weeks smallint not null default 4 check (notice_weeks between 0 and 26),
    -- UK GDPR: we may keep a candidate's details until this date (consent or legitimate
    -- interest review). After it, retention_sweep() anonymises them.
    retain_until date not null default (current_date + 365),
    anonymised_at timestamptz,
    merged_into bigint references candidate (candidate_id),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    -- Weighted document for full-text search: headline counts most, then CV body.
    search_doc tsvector generated always as (
        setweight(to_tsvector('english', coalesce(headline, '')), 'A')
        || setweight(to_tsvector('english', coalesce(cv_text, '')), 'C')
    ) stored,
    constraint candidate_contactable check (
        anonymised_at is not null or email is not null or phone is not null
    ),
    constraint candidate_not_merged_into_self check (merged_into is distinct from candidate_id)
);

-- One live record per person: a normalised email may appear once among unmerged, live rows.
create unique index candidate_email_norm_live_uidx
on candidate (email_norm)
where merged_into is null and anonymised_at is null;

create index candidate_phone_norm_idx on candidate (phone_norm) where phone_norm is not null;

create trigger candidate_updated_at
before update on candidate
for each row execute function set_updated_at();

-- Skills form a tree: "Python" sits under "Programming languages" under "Software engineering".
-- Asking for a parent skill matches anyone who has any skill beneath it.
create table skill (
    skill_id bigint generated always as identity primary key,
    name text not null unique,
    parent_id bigint references skill (skill_id),
    constraint skill_not_own_parent check (parent_id is distinct from skill_id)
);

create index skill_parent_idx on skill (parent_id);

-- Stops cycles in the tree, which would make the recursive matching queries loop.
create function skill_no_cycle() returns trigger
language plpgsql
as $$
begin
    if new.parent_id is not null and exists (
        with recursive up as (
            select s.skill_id, s.parent_id
            from skill as s
            where s.skill_id = new.parent_id
            union all
            select s.skill_id, s.parent_id
            from skill as s
            inner join up on s.skill_id = up.parent_id
        ) cycle skill_id set is_cycle using path
        select 1 from up where up.skill_id = new.skill_id
    ) then
        raise exception 'skill % would become its own ancestor', new.name
            using errcode = '23514';
    end if;
    return new;
end;
$$;

create trigger skill_no_cycle
before insert or update of parent_id on skill
for each row execute function skill_no_cycle();

create table candidate_skill (
    candidate_id bigint not null references candidate (candidate_id) on delete cascade,
    skill_id bigint not null references skill (skill_id),
    years numeric(3, 1) not null default 0 check (years between 0 and 50),
    primary key (candidate_id, skill_id)
);

create index candidate_skill_skill_idx on candidate_skill (skill_id, candidate_id);

-- Every skill with all of its descendants (including itself). Small, so a view is enough.
create view skill_closure as
with recursive tree as (
    select
        skill_id as ancestor_id,
        skill_id as descendant_id,
        0 as depth
    from skill
    union all
    select
        t.ancestor_id,
        s.skill_id,
        t.depth + 1 as depth
    from tree as t
    inner join skill as s on t.descendant_id = s.parent_id
)

select
    ancestor_id,
    descendant_id,
    depth
from tree;
