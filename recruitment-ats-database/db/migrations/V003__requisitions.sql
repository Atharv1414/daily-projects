-- Requisitions (vacancies a client has asked us to fill), their skill requirements and their
-- screening questions.

create type requisition_status as enum ('draft', 'open', 'on_hold', 'filled', 'closed');

create table requisition (
    requisition_id bigint generated always as identity primary key,
    client_id bigint not null references client (client_id),
    hiring_manager_id bigint not null references app_user (user_id),
    owner_id bigint not null references app_user (user_id),
    title text not null,
    description text not null default '',
    postcode_area text check (postcode_area ~ '^[A-Z]{1,2}$'),
    remote_ok boolean not null default false,
    salary_min integer not null check (salary_min >= 10000),
    salary_max integer not null,
    salary_mid integer generated always as ((salary_min + salary_max) / 2) stored,
    openings smallint not null default 1 check (openings between 1 and 50),
    filled smallint not null default 0,
    status requisition_status not null default 'draft',
    -- Knock-out screening rules, checked against each application's answers. Each rule is
    -- {"question": key, "op": "eq" | "gte" | "lte", "value": ...}.
    screening_rules jsonb not null default '[]'::jsonb,
    opened_at timestamptz,
    closed_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    search_doc tsvector generated always as (
        setweight(to_tsvector('english', coalesce(title, '')), 'A')
        || setweight(to_tsvector('english', coalesce(description, '')), 'C')
    ) stored,
    constraint requisition_salary_band check (
        salary_max >= salary_min and salary_max <= salary_min * 2
    ),
    constraint requisition_fill_bounds check (filled between 0 and openings),
    constraint requisition_screening_rules_array check (jsonb_typeof(screening_rules) = 'array'),
    constraint requisition_opened_when_live check (status = 'draft' or opened_at is not null)
);

create index requisition_client_status_idx on requisition (client_id, status);
create index requisition_owner_idx on requisition (owner_id) where status in ('open', 'on_hold');
create index requisition_search_idx on requisition using gin (search_doc);

create trigger requisition_updated_at
before update on requisition
for each row execute function set_updated_at();

-- Hiring managers must work for the client that owns the requisition, and owners must be
-- recruiters. A cross-table rule, so it cannot be a CHECK constraint.
create function requisition_check_people() returns trigger
language plpgsql
as $$
begin
    if not exists (
        select 1 from app_user
        where user_id = new.hiring_manager_id and role = 'hiring_manager' and client_id = new.client_id
    ) then
        raise exception 'hiring manager % does not work for client %',
            new.hiring_manager_id, new.client_id using errcode = '23514';
    end if;
    if not exists (
        select 1 from app_user
        where user_id = new.owner_id and role in ('recruiter', 'team_lead') and active
    ) then
        raise exception 'requisition owner % is not an active recruiter', new.owner_id
            using errcode = '23514';
    end if;
    if new.status = 'open' and new.opened_at is null then
        new.opened_at := now();
    end if;
    if new.status in ('filled', 'closed') and new.closed_at is null then
        new.closed_at := now();
    end if;
    return new;
end;
$$;

create trigger requisition_check_people
before insert or update on requisition
for each row execute function requisition_check_people();

create table requisition_skill (
    requisition_id bigint not null references requisition (requisition_id) on delete cascade,
    skill_id bigint not null references skill (skill_id),
    must_have boolean not null default false,
    min_years numeric(3, 1) not null default 0 check (min_years >= 0),
    weight smallint not null default 1 check (weight between 1 and 5),
    primary key (requisition_id, skill_id)
);

-- Validates a single knock-out rule's shape so a typo cannot silently pass every applicant.
create function screening_rule_is_valid(p_rule jsonb) returns boolean
language sql
immutable
as $$
    select
        jsonb_typeof(p_rule) = 'object'
        and p_rule ? 'question'
        and p_rule ? 'op'
        and p_rule ? 'value'
        and p_rule ->> 'op' in ('eq', 'gte', 'lte')
        and (p_rule ->> 'op' = 'eq' or jsonb_typeof(p_rule -> 'value') = 'number');
$$;

create function requisition_check_rules() returns trigger
language plpgsql
as $$
declare
    v_rule jsonb;
begin
    for v_rule in select value from jsonb_array_elements(new.screening_rules) loop
        if not screening_rule_is_valid(v_rule) then
            raise exception 'invalid screening rule: %', v_rule using errcode = '22023';
        end if;
    end loop;
    return new;
end;
$$;

create trigger requisition_check_rules
before insert or update of screening_rules on requisition
for each row execute function requisition_check_rules();

-- Returns the rules an answer set fails. Missing answers fail the rule.
create function failed_screening_rules(p_rules jsonb, p_answers jsonb) returns jsonb
language sql
immutable
as $$
    select coalesce(jsonb_agg(r.rule), '[]'::jsonb)
    from jsonb_array_elements(p_rules) as r (rule)
    where not coalesce(
        case r.rule ->> 'op'
            when 'eq' then p_answers -> (r.rule ->> 'question') = r.rule -> 'value'
            -- CASE guarantees the cast only runs on numbers (AND does not promise an order).
            when 'gte' then case
                when jsonb_typeof(p_answers -> (r.rule ->> 'question')) = 'number' then
                    (p_answers ->> (r.rule ->> 'question'))::numeric
                    >= (r.rule ->> 'value')::numeric
            end
            when 'lte' then case
                when jsonb_typeof(p_answers -> (r.rule ->> 'question')) = 'number' then
                    (p_answers ->> (r.rule ->> 'question'))::numeric
                    <= (r.rule ->> 'value')::numeric
            end
        end,
        false
    );
$$;
