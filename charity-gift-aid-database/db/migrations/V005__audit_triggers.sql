-- Audit history for the tables a regulator or an HMRC compliance check would ask about.
-- Donations are audited on update and delete only: inserts are the bulk of traffic and the
-- donation row itself is the record of the insert.

create trigger charity_audit after insert or update or delete on charity
for each row execute function audit_row('charity_id');

create trigger supporter_audit after insert or update or delete on supporter
for each row execute function audit_row('supporter_id');

create trigger declaration_audit after insert or update or delete on gift_aid_declaration
for each row execute function audit_row('declaration_id');

create trigger donation_audit after update or delete on donation
for each row execute function audit_row('donation_id');

-- Audit rows are evidence: nobody, including the finance role, may change or remove them.
create function forbid_audit_change() returns trigger
language plpgsql
as $$
begin
    raise exception 'audit_log is append-only' using errcode = '42501';
end;
$$;

create trigger audit_log_append_only before update or delete on audit_log
for each row execute function forbid_audit_change();

-- What a row looked like at a point in time, rebuilt by replaying its audit changes in order.
create function supporter_as_of(p_supporter_id bigint, p_at timestamptz) returns jsonb
language sql
stable
as $$
    with recursive history as (
        select
            a.changes as state,
            a.changed_at,
            row_number() over (order by a.changed_at, a.audit_id) as step
        from audit_log as a
        where
            a.table_name = 'supporter'
            and a.row_key = p_supporter_id::text
            and a.action = 'insert'
            and a.changed_at <= p_at
        union all
        select
            h.state || (
                select coalesce(jsonb_object_agg(c.key, c.value -> 'to'), '{}')
                from jsonb_each(u.changes) as c
            ),
            u.changed_at,
            h.step + 1
        from history as h
        cross join lateral (
            select a.changes, a.changed_at
            from audit_log as a
            where
                a.table_name = 'supporter'
                and a.row_key = p_supporter_id::text
                and a.action = 'update'
                and a.changed_at <= p_at
            order by a.changed_at, a.audit_id
            offset h.step - 1 limit 1
        ) as u
    )

    select h.state
    from history as h
    order by h.step desc
    limit 1
$$;
