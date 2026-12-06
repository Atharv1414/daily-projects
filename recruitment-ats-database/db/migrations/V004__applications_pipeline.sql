-- Applications and the hiring pipeline as an enforced state machine with full stage history.
--
-- Custom SQLSTATEs used across the schema:
--   AT001 invalid stage transition       AT005 interview outside working hours
--   AT002 requisition not open           AT006 requisition already filled
--   AT003 candidate not available        AT007 offer not live
--   AT004 candidate owned by a colleague AT008 wrong stage for this action

create table application (
    application_id bigint generated always as identity primary key,
    candidate_id bigint not null references candidate (candidate_id),
    requisition_id bigint not null references requisition (requisition_id),
    source candidate_source not null,
    -- The recruiter who introduced the candidate (null for direct applications).
    submitted_by bigint references app_user (user_id),
    stage application_stage not null default 'applied',
    stage_entered_at timestamptz not null,
    applied_at timestamptz not null,
    answers jsonb not null default '{}'::jsonb,
    rejection_reason text,
    constraint application_once_per_requisition unique (candidate_id, requisition_id),
    constraint application_answers_object check (jsonb_typeof(answers) = 'object'),
    constraint application_rejection_has_reason check (
        stage <> 'rejected' or rejection_reason is not null
    ),
    constraint application_stage_after_applied check (stage_entered_at >= applied_at)
);

create index application_requisition_stage_idx on application (requisition_id, stage);
create index application_candidate_idx on application (candidate_id, applied_at);
-- The stalled-applications report only looks at live applications.
create index application_live_stage_entered_idx on application (stage_entered_at)
where stage not in ('hired', 'rejected', 'withdrawn');

-- Allowed moves. system_only transitions can only be made by the database itself (for
-- example hired, which only accept_offer() may set).
create table stage_transition (
    from_stage application_stage not null,
    to_stage application_stage not null,
    system_only boolean not null default false,
    primary key (from_stage, to_stage),
    constraint stage_transition_moves check (from_stage <> to_stage)
);

insert into stage_transition (from_stage, to_stage, system_only) values
('applied', 'screening', false),
('applied', 'rejected', false),
('applied', 'withdrawn', false),
('screening', 'shortlisted', false),
('screening', 'rejected', false),
('screening', 'withdrawn', false),
('shortlisted', 'interview', false),
('shortlisted', 'rejected', false),
('shortlisted', 'withdrawn', false),
('interview', 'offer', true),
('interview', 'rejected', false),
('interview', 'withdrawn', false),
('offer', 'hired', true),
('offer', 'rejected', false),
('offer', 'withdrawn', false),
-- A rejected candidate can be reconsidered (for example when the first choice declines).
('rejected', 'shortlisted', false);

-- One row per stage an application has been in. The ranges of one application never overlap,
-- and exactly one is open (upper bound infinite) at any time.
create table application_stage_history (
    application_id bigint not null references application (application_id) on delete cascade,
    stage application_stage not null,
    during tstzrange not null,
    changed_by bigint references app_user (user_id),
    reason text,
    constraint stage_history_no_overlap exclude using gist (
        application_id with =, during with &&
    ),
    constraint stage_history_lower_bound check (lower_inc(during) and not lower_inf(during)),
    constraint stage_history_not_empty check (not isempty(during))
);

create unique index stage_history_one_open_uidx
on application_stage_history (application_id)
where upper_inf(during);

-- The stage column may only change through move_application(), which keeps history in step.
create function application_guard_stage() returns trigger
language plpgsql
as $$
begin
    if tg_op = 'INSERT' then
        if new.stage <> 'applied' then
            raise exception 'applications start in the applied stage' using errcode = 'AT001';
        end if;
        new.stage_entered_at := new.applied_at;
        return new;
    end if;
    if new.stage is distinct from old.stage
        and coalesce(current_setting('ats.stage_change', true), '') <> 'on' then
        raise exception 'stage changes must go through move_application()'
            using errcode = 'AT001';
    end if;
    return new;
end;
$$;

create trigger application_guard_stage
before insert or update on application
for each row execute function application_guard_stage();

create function application_open_history() returns trigger
language plpgsql
as $$
begin
    insert into application_stage_history (application_id, stage, during, changed_by, reason)
    values (
        new.application_id, 'applied', tstzrange(new.applied_at, null, '[)'),
        new.submitted_by, 'application received'
    );
    return null;
end;
$$;

create trigger application_open_history
after insert on application
for each row execute function application_open_history();

-- Moves an application to a new stage. p_system is only honoured when the caller has set
-- ats.system = 'on' for the transaction (the database's own functions do this).
create function move_application(
    p_application_id bigint,
    p_to application_stage,
    p_reason text default null,
    p_at timestamptz default clock_timestamp()
) returns application_stage
language plpgsql
as $$
declare
    v_app application;
    v_rule stage_transition;
begin
    select * into v_app from application where application_id = p_application_id for update;
    if not found then
        raise exception 'application % not found', p_application_id using errcode = 'P0002';
    end if;

    select * into v_rule from stage_transition where from_stage = v_app.stage and to_stage = p_to;
    if not found then
        raise exception 'cannot move application % from % to %', p_application_id, v_app.stage, p_to
            using errcode = 'AT001';
    end if;
    if v_rule.system_only and coalesce(current_setting('ats.system', true), '') <> 'on' then
        raise exception 'moving to % is done by the system, not by hand', p_to
            using errcode = 'AT001';
    end if;
    if p_to = 'rejected' and nullif(trim(p_reason), '') is null then
        raise exception 'a rejection needs a reason (it is shared with the candidate on request)'
            using errcode = '23514';
    end if;
    if p_at <= v_app.stage_entered_at then
        raise exception 'stage change at % is not after the current stage began (%)',
            p_at, v_app.stage_entered_at using errcode = '22008';
    end if;

    update application_stage_history
    set during = tstzrange(lower(during), p_at, '[)')
    where application_id = p_application_id and upper_inf(during);

    insert into application_stage_history (application_id, stage, during, changed_by, reason)
    values (p_application_id, p_to, tstzrange(p_at, null, '[)'), current_app_user(), p_reason);

    perform set_config('ats.stage_change', 'on', true);
    update application
    set
        stage = p_to,
        stage_entered_at = p_at,
        rejection_reason = case when p_to = 'rejected' then p_reason end
    where application_id = p_application_id;
    perform set_config('ats.stage_change', 'off', true);

    return p_to;
end;
$$;

-- Runs a statement with the system flag on, restoring it afterwards.
create function as_system(p_on boolean) returns void
language sql
as $$
    select set_config('ats.system', case when p_on then 'on' else 'off' end, true);
$$;

-- Fee ownership: the first recruiter to introduce a candidate to a client owns that
-- introduction for six months. Ownership periods for one candidate at one client never overlap.
create table candidate_ownership (
    client_id bigint not null references client (client_id),
    candidate_id bigint not null references candidate (candidate_id),
    recruiter_id bigint not null references app_user (user_id),
    valid daterange not null,
    constraint candidate_ownership_no_overlap exclude using gist (
        client_id with =, candidate_id with =, valid with &&
    )
);

-- Submits a candidate to a requisition. Knock-out screening runs immediately: a failing
-- application is stored (so the candidate gets an answer) and rejected with the reasons.
create function submit_application(
    p_candidate_id bigint,
    p_requisition_id bigint,
    p_source candidate_source,
    p_answers jsonb default '{}'::jsonb,
    p_submitted_by bigint default null,
    p_at timestamptz default clock_timestamp()
) returns bigint
language plpgsql
as $$
declare
    v_req requisition;
    v_cand candidate;
    v_owner candidate_ownership;
    v_failed jsonb;
    v_id bigint;
begin
    select * into v_req from requisition where requisition_id = p_requisition_id for share;
    if not found or v_req.status <> 'open' then
        raise exception 'requisition % is not open for applications', p_requisition_id
            using errcode = 'AT002';
    end if;

    select * into v_cand from candidate where candidate_id = p_candidate_id;
    if not found or v_cand.anonymised_at is not null or v_cand.merged_into is not null then
        raise exception 'candidate % is not available', p_candidate_id using errcode = 'AT003';
    end if;

    -- Recruiter introductions claim (or must respect) six months of fee ownership.
    if p_submitted_by is not null then
        select * into v_owner
        from candidate_ownership
        where
            client_id = v_req.client_id
            and candidate_id = p_candidate_id
            and valid @> p_at::date;
        if found and v_owner.recruiter_id <> p_submitted_by then
            raise exception 'candidate % was introduced to this client by user % (owned until %)',
                p_candidate_id, v_owner.recruiter_id, upper(v_owner.valid) - 1
                using errcode = 'AT004';
        elsif not found then
            -- A back-dated submission must stop where a later claim begins, never overlap it.
            insert into candidate_ownership (client_id, candidate_id, recruiter_id, valid)
            select
                v_req.client_id, p_candidate_id, p_submitted_by,
                daterange(p_at::date, least((p_at + interval '6 months')::date, min(lower(o.valid))), '[)')
            from (select 1) as one
            left join candidate_ownership as o
                on
                    o.client_id = v_req.client_id
                    and o.candidate_id = p_candidate_id
                    and lower(o.valid) > p_at::date;
        end if;
    end if;

    insert into application (
        candidate_id, requisition_id, source, submitted_by, applied_at, stage_entered_at, answers
    )
    values (p_candidate_id, p_requisition_id, p_source, p_submitted_by, p_at, p_at, p_answers)
    returning application_id into v_id;

    v_failed := failed_screening_rules(v_req.screening_rules, p_answers);
    if not v_cand.right_to_work then
        v_failed := v_failed || jsonb_build_array(jsonb_build_object('question', 'right_to_work'));
    end if;
    if jsonb_array_length(v_failed) > 0 then
        perform move_application(
            v_id, 'rejected',
            'knock-out: ' || (
                select string_agg(f ->> 'question', ', ') from jsonb_array_elements(v_failed) as f
            ),
            p_at + interval '1 second'
        );
    end if;
    return v_id;
end;
$$;
