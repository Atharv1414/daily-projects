-- What the distributor sells. A deal has lines (one licence each) and lines may promise holdbacks:
-- "while we have it on pay television, you won't put it on free television".
create type deal_status as enum (
    'draft', 'offered', 'signed', 'withdrawn', 'expired', 'terminated'
);

create table licensee (
    licensee_id integer generated always as identity primary key,
    licensee_name text not null unique
);

create table deal (
    deal_id integer generated always as identity primary key,
    licensee_id integer not null references licensee (licensee_id),
    sales_team text not null check (sales_team in ('UK', 'EUROPE', 'AMERICAS', 'REST')),
    status deal_status not null default 'draft',
    hold_until timestamptz,
    created_at timestamptz not null default now(),
    check ((status = 'offered') = (hold_until is not null))
);
create index deal_hold_idx on deal (hold_until) where status = 'offered';
create index deal_licensee_idx on deal (licensee_id);

create table deal_line (
    line_id integer generated always as identity primary key,
    deal_id integer not null references deal (deal_id) on delete cascade,
    work_id integer not null references work (work_id),
    territory_id integer not null references territory (territory_id),
    excluded_territories integer [] not null default '{}',
    media_id integer not null references media (media_id),
    period daterange not null,
    is_exclusive boolean not null,
    fee_pence bigint not null default 0 check (fee_pence >= 0),
    -- Television licences are sold by the run: a transmission and its repeats within run_days.
    max_runs integer check (max_runs > 0),
    run_days integer not null default 7 check (run_days between 1 and 60),
    check (
        not isempty(period) and lower(period) is not null and upper(period) is not null
        and lower_inc(period)
    )
);
create index deal_line_deal_idx on deal_line (deal_id);
create index deal_line_work_idx on deal_line (work_id);

create table holdback (
    line_id integer not null references deal_line (line_id) on delete cascade,
    media_id integer not null references media (media_id),
    -- Counted from the licence's first day. A null end means "until the licence ends".
    days_before_start integer not null default 0 check (days_before_start >= 0),
    days_after_start integer check (days_after_start > 0),
    primary key (line_id, media_id)
);

-- Append-only record of what happened to each deal, and who did it.
create table deal_event (
    event_id bigint generated always as identity primary key,
    deal_id integer not null references deal (deal_id),
    happened_at timestamptz not null default now(),
    actor text not null default session_user,
    from_status deal_status,
    to_status deal_status not null,
    note text
);
create index deal_event_deal_idx on deal_event (deal_id, event_id);

create function log_deal_status() returns trigger
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
    if tg_op = 'INSERT' then
        insert into deal_event (deal_id, to_status) values (new.deal_id, new.status);
    elsif new.status is distinct from old.status then
        insert into deal_event (deal_id, from_status, to_status, note)
        values (new.deal_id, old.status, new.status,
                nullif(current_setting('rights.note', true), ''));
    end if;
    return null;
end;
$$;
create trigger deal_status_log
after insert or update of status on deal
for each row execute function log_deal_status();

create function refuse_change() returns trigger
language plpgsql
as $$
begin
    raise exception '% is append-only', tg_table_name using errcode = '55000';
end;
$$;
create trigger deal_event_append_only
before update or delete or truncate on deal_event
for each statement execute function refuse_change();
