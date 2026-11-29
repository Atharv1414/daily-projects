-- Tenants, their campaigns and funds, supporters, and peer-to-peer fundraising teams.

create table charity (
    charity_id bigint generated always as identity primary key,
    name text not null,
    -- HMRC charities reference, e.g. AB12345 or X1234.
    hmrc_reference text not null unique check (hmrc_reference ~ '^[A-Z]{1,2}[0-9]{3,6}$'),
    registered_number text not null unique,
    -- Month in which the charity's accounting year ends; drives LYBUNT and claim periods.
    year_end_month smallint not null default 3 check (year_end_month between 1 and 12),
    created_at timestamptz not null default now()
);

create table fund (
    fund_id bigint generated always as identity primary key,
    charity_id bigint not null references charity,
    name text not null,
    is_restricted boolean not null default false,
    unique (charity_id, fund_id),
    unique (charity_id, name)
);

create table campaign (
    campaign_id bigint generated always as identity primary key,
    charity_id bigint not null references charity,
    code text not null check (code ~ '^[A-Z0-9-]{3,20}$'),
    name text not null,
    starts_on date not null,
    ends_on date,
    target_pence bigint check (target_pence > 0),
    unique (charity_id, campaign_id),
    unique (charity_id, code),
    check (ends_on is null or ends_on >= starts_on)
);

create table supporter (
    supporter_id bigint generated always as identity primary key,
    charity_id bigint not null references charity,
    title text,
    first_name text,
    last_name text,
    -- Gift Aid claims need the house name or number and postcode, not the full address.
    house text,
    postcode text check (postcode ~ '^[A-Z]{1,2}[0-9][A-Z0-9]? [0-9][A-Z]{2}$'),
    email text check (email ~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'),
    is_deceased boolean not null default false,
    -- Consent per channel, e.g. {"email": {"granted": true, "at": "2025-04-01"}, "phone": {...}}.
    consent jsonb not null default '{}' check (jsonb_typeof(consent) = 'object'),
    erased_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    search tsvector generated always as (
        to_tsvector(
            'simple',
            coalesce(first_name, '') || ' ' || coalesce(last_name, '') || ' '
            || coalesce(postcode, '') || ' ' || coalesce(email, '')
        )
    ) stored,
    unique (charity_id, supporter_id),
    -- An erased supporter keeps their id (donations still need it) but loses every personal field.
    check (
        erased_at is null and last_name is not null
        or erased_at is not null and first_name is null and last_name is null and email is null
    )
);

create index supporter_search_idx on supporter using gin (search);
create index supporter_consent_idx on supporter using gin (consent jsonb_path_ops);
create unique index supporter_email_uq on supporter (charity_id, lower(email))
where email is not null and erased_at is null;
create index supporter_postcode_idx on supporter (charity_id, postcode);

create trigger supporter_updated_at before update on supporter
for each row execute function touch_updated_at();

-- Peer-to-peer fundraising: teams nest inside teams
-- (a company, its regional offices, their squads).
create table fundraising_team (
    team_id bigint generated always as identity primary key,
    charity_id bigint not null references charity,
    parent_team_id bigint references fundraising_team,
    name text not null,
    unique (charity_id, team_id),
    check (parent_team_id is distinct from team_id)
);

create index fundraising_team_parent_idx on fundraising_team (parent_team_id);

-- A team cannot become its own ancestor; a recursive walk up the tree catches cycles at write time.
create function prevent_team_cycle() returns trigger
language plpgsql
as $$
begin
    if new.parent_team_id is null then
        return new;
    end if;
    if exists (
        with recursive ancestors as (
            select t.team_id, t.parent_team_id
            from fundraising_team as t
            where t.team_id = new.parent_team_id
            union all
            select t.team_id, t.parent_team_id
            from fundraising_team as t
            inner join ancestors as a on t.team_id = a.parent_team_id
        )
        select 1 from ancestors where team_id = new.team_id
    ) then
        raise exception 'team % would become its own ancestor', new.team_id using errcode = '23514';
    end if;
    return new;
end;
$$;

create trigger fundraising_team_no_cycle before insert or update of parent_team_id
on fundraising_team for each row execute function prevent_team_cycle();

create table fundraising_page (
    page_id bigint generated always as identity primary key,
    charity_id bigint not null,
    team_id bigint,
    owner_supporter_id bigint not null,
    title text not null,
    target_pence bigint check (target_pence > 0),
    unique (charity_id, page_id),
    foreign key (charity_id, team_id) references fundraising_team (charity_id, team_id),
    foreign key (charity_id, owner_supporter_id) references supporter (charity_id, supporter_id)
);
