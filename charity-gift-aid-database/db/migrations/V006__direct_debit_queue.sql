-- Regular giving by Direct Debit. Each mandate produces one collection job per due date; workers
-- claim jobs with FOR UPDATE SKIP LOCKED, so any number can run in parallel without taking the
-- same job, and a crashed worker's jobs are put back on the queue after a timeout.

create table mandate (
    mandate_id bigint generated always as identity primary key,
    charity_id bigint not null,
    supporter_id bigint not null,
    reference text not null unique check (reference ~ '^[A-Z0-9]{6,18}$'),
    amount_pence bigint not null check (amount_pence between 100 and 100000),
    collection_day smallint not null check (collection_day between 1 and 28),
    campaign_id bigint,
    status text not null default 'active' check (status in ('active', 'suspended', 'cancelled')),
    starts_on date not null,
    cancelled_on date,
    consecutive_failures integer not null default 0,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (charity_id, mandate_id),
    foreign key (charity_id, supporter_id) references supporter (charity_id, supporter_id),
    foreign key (charity_id, campaign_id) references campaign (charity_id, campaign_id),
    check ((status = 'cancelled') = (cancelled_on is not null))
);

create index mandate_day_idx on mandate (collection_day) where status = 'active';

create trigger mandate_updated_at before update on mandate
for each row execute function touch_updated_at();

create trigger mandate_audit after insert or update or delete on mandate
for each row execute function audit_row('mandate_id');

create table collection_job (
    job_id bigint generated always as identity primary key,
    charity_id bigint not null,
    mandate_id bigint not null,
    due_on date not null,
    state text not null default 'queued' check (
        state in ('queued', 'running', 'succeeded', 'dead')
    ),
    attempts integer not null default 0 check (attempts >= 0),
    max_attempts integer not null default 3 check (max_attempts between 1 and 10),
    run_after timestamptz not null default now(),
    locked_by text,
    locked_at timestamptz,
    last_error text,
    donation_id bigint,
    created_at timestamptz not null default now(),
    unique (mandate_id, due_on),
    foreign key (charity_id, mandate_id) references mandate (charity_id, mandate_id),
    check ((state = 'running') = (locked_by is not null))
);

-- The only index the worker's hot query needs: queued jobs in the order they become due.
create index collection_job_ready_idx on collection_job (run_after, job_id) where state = 'queued';

-- Queues a job for every active mandate due on a date. Rerunning for the same date adds nothing.
create function schedule_collections(p_on date) returns integer
language plpgsql
as $$
declare
    v_count integer;
begin
    insert into collection_job (charity_id, mandate_id, due_on, run_after)
    select m.charity_id, m.mandate_id, p_on, p_on::timestamptz
    from mandate as m
    where
        m.status = 'active'
        and m.starts_on <= p_on
        and m.collection_day = extract(day from p_on)
    on conflict (mandate_id, due_on) do nothing;
    get diagnostics v_count = row_count;
    return v_count;
end;
$$;

-- Hands up to p_limit ready jobs to one worker. SKIP LOCKED means two workers calling this at
-- the same moment get disjoint sets instead of queueing behind each other.
create function claim_collection_jobs(p_worker text, p_limit integer default 50)
returns setof collection_job
language sql
as $$
    with ready as (
        select j.job_id
        from collection_job as j
        where j.state = 'queued' and j.run_after <= now()
        order by j.run_after, j.job_id
        limit p_limit
        for update skip locked
    )

    update collection_job as j
    set state = 'running',
        locked_by = p_worker,
        locked_at = now(),
        attempts = j.attempts + 1
    from ready
    where j.job_id = ready.job_id
    returning j.*
$$;

-- Records the bank's answer. Codes follow the BACS ARUDD style:
--   0 refer to payer (try again later), 1 instruction cancelled, 2 payer deceased,
--   5 no account, anything else is treated as temporary.
create function complete_collection_job(
    p_job_id bigint,
    p_worker text,
    p_paid boolean,
    p_reason_code text default null
) returns text
language plpgsql
as $$
declare
    v_job collection_job;
    v_mandate mandate;
    v_donation bigint;
    v_final boolean;
begin
    select * into v_job from collection_job where job_id = p_job_id for update;
    if v_job.job_id is null then
        raise exception 'job % not found', p_job_id using errcode = 'P0002';
    end if;
    -- A worker that lost its lease (requeued after a timeout) must not overwrite the new owner.
    if v_job.state <> 'running' or v_job.locked_by <> p_worker then
        raise exception 'job % is not held by %', p_job_id, p_worker using errcode = '55000';
    end if;

    select * into v_mandate from mandate where mandate_id = v_job.mandate_id for update;

    if p_paid then
        v_donation := record_donation(
            v_job.charity_id, 'dd-' || v_job.job_id, v_mandate.supporter_id, v_mandate.amount_pence,
            'direct_debit', v_job.due_on, v_mandate.campaign_id
        );
        update collection_job
        set state = 'succeeded', donation_id = v_donation, locked_by = null, locked_at = null
        where job_id = p_job_id;
        update mandate set consecutive_failures = 0 where mandate_id = v_mandate.mandate_id;
        return 'succeeded';
    end if;

    v_final := p_reason_code in ('1', '2', '5') or v_job.attempts >= v_job.max_attempts;
    update collection_job
    set state = case when v_final then 'dead' else 'queued' end,
        -- Exponential back-off: 1, 2, 4 days.
        run_after = now() + interval '1 day' * power(2, v_job.attempts - 1),
        last_error = 'ARUDD ' || coalesce(p_reason_code, '?'),
        locked_by = null,
        locked_at = null
    where job_id = p_job_id;

    if p_reason_code in ('1', '2', '5') then
        update mandate set status = 'cancelled', cancelled_on = v_job.due_on
        where mandate_id = v_mandate.mandate_id;
    elsif v_final then
        update mandate
        set consecutive_failures = consecutive_failures + 1,
            status = case when consecutive_failures + 1 >= 3 then 'suspended' else status end
        where mandate_id = v_mandate.mandate_id;
    end if;

    if p_reason_code = '2' then
        update supporter set is_deceased = true where supporter_id = v_mandate.supporter_id;
    end if;

    return case when v_final then 'dead' else 'retry' end;
end;
$$;

-- Puts back jobs whose worker went quiet. Their attempt still counts, so a poison job dies.
create function requeue_stale_jobs(p_older_than interval) returns integer
language plpgsql
as $$
declare
    v_count integer;
begin
    update collection_job
    set state = case when attempts >= max_attempts then 'dead' else 'queued' end,
        last_error = 'lease expired on ' || locked_by,
        locked_by = null,
        locked_at = null
    where state = 'running' and locked_at < now() - p_older_than;
    get diagnostics v_count = row_count;
    return v_count;
end;
$$;
