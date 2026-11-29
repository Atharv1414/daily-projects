-- Foundation: extensions, application roles, tenant context and the shared trigger functions.
--
-- The platform hosts several charities in one database. Every charity-owned row carries charity_id,
-- and the caller says which charity it is acting for with:  set app.charity_id = '<id>'.
-- Row-level security (V009) turns that setting into a hard wall between tenants.

create extension if not exists btree_gist;

-- Roles are cluster-wide, so create them only if a previous database on the cluster has not.
do $$
declare
    r text;
begin
    foreach r in array array[
        'giving_fundraiser',  -- supporter care and fundraising staff
        'giving_finance',     -- finance team: Gift Aid claims, refunds, erasure
        'giving_auditor',     -- read-only, including the audit log
        'giving_worker'       -- the direct debit collection worker
    ] loop
        if not exists (select 1 from pg_roles where rolname = r) then
            execute format('create role %I nologin', r);
        end if;
    end loop;
end;
$$;

-- The charity the session is acting for, or null when none is set.
create function current_charity() returns bigint
language sql
stable
as $$
    select nullif(current_setting('app.charity_id', true), '')::bigint
$$;

-- The person behind the request (set by the application), falling back to the database role.
create function current_actor() returns text
language sql
stable
as $$
    select coalesce(nullif(current_setting('app.user', true), ''), current_user::text)
$$;

create function touch_updated_at() returns trigger
language plpgsql
as $$
begin
    new.updated_at := now();
    return new;
end;
$$;

-- One audit table for every audited table. It stores only the columns that changed, so a
-- consent toggle costs a few bytes rather than a copy of the whole supporter row.
create table audit_log (
    audit_id bigint generated always as identity primary key,
    table_name text not null,
    row_key text not null,
    action text not null check (action in ('insert', 'update', 'delete')),
    charity_id bigint,
    actor text not null default current_actor(),
    changed_at timestamptz not null default now(),
    changes jsonb not null
);

create index audit_log_row_idx on audit_log (table_name, row_key, changed_at);

create function audit_row() returns trigger
language plpgsql
as $$
declare
    v_old jsonb := case when tg_op <> 'INSERT' then to_jsonb(old) end;
    v_new jsonb := case when tg_op <> 'DELETE' then to_jsonb(new) end;
    v_key_column text := tg_argv[0];
    v_changes jsonb;
begin
    if tg_op = 'UPDATE' then
        select coalesce(jsonb_object_agg(n.key, jsonb_build_object('from', v_old -> n.key, 'to', n.value)), '{}')
        into v_changes
        from jsonb_each(v_new) as n
        where n.value is distinct from v_old -> n.key
            and n.key not in ('updated_at', 'search');
        if v_changes = '{}' then
            return new;
        end if;
    else
        v_changes := coalesce(v_new, v_old) - 'search';
    end if;

    insert into audit_log (table_name, row_key, action, charity_id, changes)
    values (
        tg_table_name,
        coalesce(v_new, v_old) ->> v_key_column,
        lower(tg_op),
        (coalesce(v_new, v_old) ->> 'charity_id')::bigint,
        v_changes
    );
    return coalesce(new, old);
end;
$$;
