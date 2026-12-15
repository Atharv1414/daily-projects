-- The inbox: every message from the factory floor, exactly as it arrived.
--
-- Scanners and scales resend when the network drops, so the same event can arrive many times.
-- The inbox is partitioned by month because it is the one table that only ever grows.

create table event_inbox (
    inbox_id bigint generated always as identity,
    received_at timestamptz not null,
    source text not null,
    event_ref text not null,
    payload jsonb not null,
    status inbox_status not null default 'pending',
    waiting_for text,
    attempts integer not null default 0,
    error_name text references error_code (name),
    error_message text,
    processed_at timestamptz,
    primary key (received_at, inbox_id),
    check ((status = 'waiting') = (waiting_for is not null)),
    check (status <> 'quarantined' or error_name is not null)
) partition by range (received_at);

create index event_inbox_pending_idx on event_inbox (received_at, inbox_id)
where status = 'pending';
create index event_inbox_waiting_idx on event_inbox (waiting_for)
where status = 'waiting';
create index event_inbox_quarantined_idx on event_inbox (error_name)
where status = 'quarantined';

create index event_inbox_ref_idx on event_inbox (source, event_ref);

-- A unique constraint on a partitioned table must include the partition key, which would let a
-- resend in the next month through. Uniqueness therefore lives in its own small table.
create table event_key (
    source text not null,
    event_ref text not null,
    payload_hash bytea not null,
    first_received_at timestamptz not null,
    resends integer not null default 0,
    primary key (source, event_ref)
);

create function ensure_inbox_partition(p_at timestamptz) returns void
language plpgsql
as $$
declare
    v_from date := date_trunc('month', p_at at time zone 'UTC')::date;
    v_to date := (v_from + interval '1 month')::date;
    v_name text := format('event_inbox_%s', to_char(v_from, 'YYYY_MM'));
begin
    if to_regclass(v_name) is not null then
        return;
    end if;
    -- Two sessions can reach this point together at midnight on the first of the month.
    perform pg_advisory_xact_lock(hashtext('inbox_partition'));
    if to_regclass(v_name) is null then
        execute format(
            'create table %I partition of event_inbox for values from (%L) to (%L)',
            v_name, v_from || ' 00:00+00', v_to || ' 00:00+00'
        );
    end if;
end;
$$;

-- Accepts one message. Returns 'accepted', 'duplicate' (same content again, ignored) or
-- 'conflict' (same reference, different content: kept in quarantine for a person to look at).
create function submit_event(
    p_source text,
    p_event_ref text,
    p_payload jsonb,
    p_received_at timestamptz default clock_timestamp()
) returns text
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
    -- jsonb normalises key order and spacing, so formatting differences do not matter.
    v_hash bytea := sha256(convert_to(p_payload::text, 'UTF8'));
    v_known bytea;
begin
    if coalesce(trim(p_source), '') = '' or coalesce(trim(p_event_ref), '') = '' then
        perform fail('malformed', 'source and event reference are required');
    end if;
    perform ensure_inbox_partition(p_received_at);

    insert into event_key (source, event_ref, payload_hash, first_received_at)
    values (p_source, p_event_ref, v_hash, p_received_at)
    on conflict (source, event_ref) do nothing;

    if found then
        insert into event_inbox (received_at, source, event_ref, payload)
        values (p_received_at, p_source, p_event_ref, p_payload);
        return 'accepted';
    end if;

    update event_key set resends = resends + 1
    where source = p_source and event_ref = p_event_ref
    returning payload_hash into v_known;
    if v_known = v_hash then
        return 'duplicate';
    end if;

    insert into event_inbox (
        received_at, source, event_ref, payload, status, error_name, error_message, processed_at
    ) values (
        p_received_at, p_source, p_event_ref, p_payload, 'quarantined', 'conflicting_resend',
        'this reference was already used for different content', p_received_at
    );
    return 'conflict';
end;
$$;
