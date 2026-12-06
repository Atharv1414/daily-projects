-- Foundation: extensions, roles, shared types and helper functions.
--
-- Larkspur Talent is a fictional UK recruitment agency placing permanent staff with client
-- employers. This database is its applicant tracking system (ATS).

create extension if not exists pg_trgm;
create extension if not exists btree_gist;

-- Application roles. Logins are granted these; the database never trusts the client to say
-- which person it is acting for without the ats.user_id setting (see V010).
do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'ats_recruiter') then
        create role ats_recruiter nologin;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'ats_hiring_manager') then
        create role ats_hiring_manager nologin;
    end if;
    if not exists (select 1 from pg_roles where rolname = 'ats_reporting') then
        create role ats_reporting nologin;
    end if;
end;
$$;

-- The hiring pipeline. Order matters: it is used for funnel reporting.
create type application_stage as enum (
    'applied', 'screening', 'shortlisted', 'interview', 'offer', 'hired', 'rejected', 'withdrawn'
);

create type candidate_source as enum (
    'careers_site', 'job_board', 'linkedin', 'referral', 'headhunted', 'agency_database'
);

create type user_role as enum ('recruiter', 'team_lead', 'hiring_manager', 'admin');

-- Keeps updated_at honest without relying on every caller to set it.
create function set_updated_at() returns trigger
language plpgsql
as $$
begin
    new.updated_at := now();
    return new;
end;
$$;

-- Lower-cased, trimmed email. Gmail-style dots and +tags are removed so the same person
-- applying as j.smith+cv@ and jsmith@ is spotted as a duplicate.
create function normalise_email(p_email text) returns text
language sql
immutable
parallel safe
as $$
    select case
        when p_email is null then null
        when lower(split_part(trim(p_email), '@', 2)) in ('gmail.com', 'googlemail.com') then
            replace(split_part(split_part(lower(trim(p_email)), '@', 1), '+', 1), '.', '')
            || '@gmail.com'
        else
            split_part(split_part(lower(trim(p_email)), '@', 1), '+', 1)
            || '@' || lower(split_part(trim(p_email), '@', 2))
    end;
$$;

-- UK phone numbers in E.164 (+447700900123). A "(0)" written after +44 is dropped. Anything
-- that is not a UK number is kept as digits.
create function normalise_uk_phone(p_phone text) returns text
language sql
immutable
parallel safe
as $$
    with cleaned as (
        select
            regexp_replace(replace(p_phone, '(0)', ''), '[^0-9+]', '', 'g') as plus,
            regexp_replace(replace(p_phone, '(0)', ''), '[^0-9]', '', 'g') as digits
    )

    select case
        when p_phone is null then null
        when plus ~ '^\+44[0-9]{10}$' then plus
        when digits ~ '^0044[0-9]{10}$' then '+' || substr(digits, 3)
        when digits ~ '^0[0-9]{10}$' then '+44' || substr(digits, 2)
        else nullif(digits, '')
    end
    from cleaned;
$$;

-- Working days between two dates (Monday to Friday; bank holidays are in a table so they can
-- be maintained without a migration).
create table bank_holiday (
    holiday date primary key,
    name text not null
);

insert into bank_holiday (holiday, name) values
('2025-12-25', 'Christmas Day'),
('2025-12-26', 'Boxing Day'),
('2026-01-01', 'New Year''s Day'),
('2026-04-03', 'Good Friday'),
('2026-04-06', 'Easter Monday'),
('2026-05-04', 'Early May bank holiday'),
('2026-05-25', 'Spring bank holiday'),
('2026-08-31', 'Summer bank holiday'),
('2026-12-25', 'Christmas Day'),
('2026-12-28', 'Boxing Day (substitute day)'),
('2027-01-01', 'New Year''s Day');

create function working_days_between(p_from date, p_to date) returns integer
language sql
stable
as $$
    select count(*)::integer
    from generate_series(p_from + 1, p_to, interval '1 day') as d (day)
    where
        extract(isodow from d.day) < 6
        and not exists (select 1 from bank_holiday as b where b.holiday = d.day::date);
$$;

-- Who the current session is acting for. Set by the application per request with
-- set_config('ats.user_id', ..., true). Null means "nobody", which RLS treats as no access.
create function current_app_user() returns bigint
language sql
stable
as $$
    select nullif(current_setting('ats.user_id', true), '')::bigint;
$$;
