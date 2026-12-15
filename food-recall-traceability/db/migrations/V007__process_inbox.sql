-- The worker: claims messages, applies each in its own subtransaction, files the failures.

-- Wakes events that were waiting for these lots to exist or have stock, or for this very event.
-- A message another worker is handling right now is skipped: waiting for it while holding locks on
-- lots that worker may need is a deadlock. rescue_waiting() picks up any that fall in the gap.
create function wake_waiting(p_event bigint) returns void
language sql
as $$
    with ready as (
        select i.received_at, i.inbox_id
        from event_inbox as i
        where i.status = 'waiting' and i.waiting_for in (
            select l.code
            from stock_move as m
            join lot as l on l.lot_id = m.lot_id
            where m.event_id = p_event and m.qty_g > 0
            union all
            select e.source || '/' || e.event_ref from applied_event as e
            where e.event_id = p_event
        )
        for update skip locked
    )

    update event_inbox as i
    set status = 'pending', waiting_for = null
    from ready as r
    where i.received_at = r.received_at and i.inbox_id = r.inbox_id;
$$;

create function apply_event(
    p_source text, p_event_ref text, p_payload jsonb, p_received_at timestamptz
) returns bigint
language plpgsql
as $$
declare
    v_type event_type;
    v_site integer;
    v_at timestamptz;
    v_event applied_event;
begin
    begin
        v_type := json_text(p_payload, 'type')::event_type;
        v_at := json_text(p_payload, 'at')::timestamptz;
    exception
        when invalid_text_representation or datetime_field_overflow or invalid_datetime_format then
            perform fail('malformed', sqlerrm);
    end;
    -- A scanner with a wrong clock would scramble the order of events. Allow a little drift.
    if v_at > p_received_at + interval '10 minutes' then
        perform fail('future_timestamp', format('happened at %s, after it was received', v_at));
    end if;
    select site_id into v_site from site where code = json_text(p_payload, 'site');
    if v_site is null then
        perform fail('unknown_reference', format('no site %s', p_payload ->> 'site'));
    end if;

    perform lock_genealogy(v_type in ('void', 'correct_input'));
    insert into applied_event (
        event_type, source, event_ref, site_id, occurred_at, received_at, details
    ) values (v_type, p_source, p_event_ref, v_site, v_at, p_received_at, p_payload)
    returning * into v_event;

    case v_type
        when 'receive' then perform apply_receive(v_event);
        when 'transform' then perform apply_transform(v_event);
        when 'despatch' then perform apply_despatch(v_event);
        when 'dispose' then perform apply_dispose(v_event);
        when 'count' then perform apply_count(v_event);
        when 'void' then perform apply_void(v_event);
        when 'correct_input' then perform apply_correct_input(v_event);
    end case;
    return v_event.event_id;
end;
$$;

-- Works through up to `p_limit` messages and returns how many it handled. Several sessions can
-- run this at once: SKIP LOCKED means they never queue behind each other.
--
-- Corrections and voids get a transaction to themselves. They need the family tree exclusively,
-- and a worker already sharing it from earlier events in its batch would deadlock with any other
-- worker in the same position.
create function process_inbox(p_limit integer default 1000) returns integer
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
    v_row record;
    v_event bigint;
    v_error error_code;
    v_wait_for text;
    v_handled integer := 0;
    v_alone boolean;
begin
    for v_row in
        select i.received_at, i.inbox_id, i.source, i.event_ref, i.payload
        from event_inbox as i
        where i.status = 'pending'
        order by i.received_at, i.inbox_id
        limit p_limit
        for update skip locked
    loop
        v_alone := coalesce(v_row.payload ->> 'type' in ('void', 'correct_input'), false);
        exit when v_alone and v_handled > 0;
        v_handled := v_handled + 1;
        begin
            v_event := apply_event(
                v_row.source, v_row.event_ref, v_row.payload, v_row.received_at
            );
            update event_inbox
            set status = 'applied', attempts = attempts + 1, processed_at = clock_timestamp(),
                error_name = null, error_message = null
            where received_at = v_row.received_at and inbox_id = v_row.inbox_id;
            perform wake_waiting(v_event);
        exception when others then
            -- Only our own codes describe a bad event. Deadlocks, disk errors and bugs must
            -- stop the worker, not be filed as somebody's bad data.
            select * into v_error from error_code where code = sqlstate;
            if v_error.code is null then
                raise;
            end if;
            get stacked diagnostics v_wait_for = pg_exception_detail;
            update event_inbox
            set status = case when v_error.retryable then 'waiting' else 'quarantined' end
                    ::inbox_status,
                waiting_for = case when v_error.retryable then v_wait_for end,
                attempts = attempts + 1, processed_at = clock_timestamp(),
                error_name = v_error.name, error_message = sqlerrm
            where received_at = v_row.received_at and inbox_id = v_row.inbox_id;
            -- A cancellation that overtook this event can now find it and cancel it.
            update event_inbox set status = 'pending', waiting_for = null
            where status = 'waiting' and waiting_for = v_row.source || '/' || v_row.event_ref;
        end;
        exit when v_alone;
    end loop;
    return v_handled;
end;
$$;

-- Catches a missed wake-up. If one worker files an event as waiting for a lot at the same moment
-- as another creates that lot, neither sees the other's uncommitted work.
create function rescue_waiting() returns integer
language plpgsql
as $$
declare
    v_count integer;
begin
    update event_inbox as i
    set status = 'pending', waiting_for = null
    where i.status = 'waiting' and (
        exists (
            select 1
            from lot as l
            join stock_move as m on m.lot_id = l.lot_id and m.qty_g > 0
            join applied_event as e on e.event_id = m.event_id
            where l.code = i.waiting_for and e.applied_at > i.processed_at - interval '1 minute'
        ) or exists (
            select 1 from applied_event as e
            where e.source = i.source and e.source || '/' || e.event_ref = i.waiting_for
        )
    );
    get diagnostics v_count = row_count;
    return v_count;
end;
$$;

-- Runs until nothing is pending, committing as it goes.
--
-- One event per transaction is the default on purpose. Each event locks its lots in a fixed order,
-- but a batch keeps every lock until it commits, and neighbouring events share lots, so two
-- workers with batches block each other constantly. A lone worker may use bigger batches.
-- PostgreSQL breaks any deadlock that remains by cancelling one side, which then simply tries
-- again.
create procedure drain_inbox(p_batch integer default 1)
language plpgsql
as $$
declare
    v_handled integer;
    v_rescued boolean := false;
begin
    loop
        begin
            v_handled := process_inbox(p_batch);
        exception when deadlock_detected then
            v_handled := 1;
        end;
        commit;
        if v_handled = 0 then
            -- Once only: an event short of stock would otherwise be rescued for ever.
            exit when v_rescued;
            perform rescue_waiting();
            commit;
            v_rescued := true;
        end if;
    end loop;
end;
$$;

-- Waiting for ever is the same as losing the event quietly.
create function expire_waiting(p_older_than interval, p_now timestamptz default now())
returns integer
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
    v_count integer;
begin
    update event_inbox
    set status = 'quarantined', waiting_for = null, error_name = 'waited_too_long',
        error_message = format('gave up: %s', error_message)
    where status = 'waiting' and received_at < p_now - p_older_than;
    get diagnostics v_count = row_count;
    return v_count;
end;
$$;

-- After a person has fixed the cause (added a missing product, say), try again.
create function retry_quarantined(p_source text, p_event_ref text) returns void
language plpgsql
security definer
set search_path = public, pg_temp
as $$
begin
    update event_inbox set status = 'pending', error_name = null, error_message = null
    where source = p_source and event_ref = p_event_ref and status = 'quarantined'
        and error_name <> 'conflicting_resend';
    if not found then
        perform fail('cannot_correct', format('nothing to retry for %s', p_event_ref));
    end if;
end;
$$;
