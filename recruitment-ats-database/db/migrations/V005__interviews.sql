-- Interviews: no double-booking of interviewers or candidates, UK working hours only, a
-- free-slot finder across several diaries, and scorecards.

create type interview_kind as enum ('phone', 'video', 'onsite', 'technical');
create type interview_status as enum ('scheduled', 'completed', 'cancelled', 'no_show');

-- Time an interviewer is unavailable for reasons outside the ATS (leave, other meetings).
create table calendar_block (
    block_id bigint generated always as identity primary key,
    user_id bigint not null references app_user (user_id),
    during tstzrange not null check (not isempty(during)),
    label text not null default 'busy'
);

create index calendar_block_user_during_idx on calendar_block using gist (user_id, during);

create table interview (
    interview_id bigint generated always as identity primary key,
    application_id bigint not null references application (application_id),
    -- Copied from the application by trigger so the exclusion constraint can use it.
    candidate_id bigint not null references candidate (candidate_id),
    interviewer_id bigint not null references app_user (user_id),
    slot tstzrange not null,
    kind interview_kind not null,
    status interview_status not null default 'scheduled',
    created_at timestamptz not null default now(),
    constraint interview_slot_length check (
        upper(slot) - lower(slot) between interval '15 minutes' and interval '4 hours'
        and lower_inc(slot) and not upper_inc(slot)
    ),
    -- Cancelled interviews free the slot; everything else holds it.
    constraint interview_interviewer_free exclude using gist (
        interviewer_id with =, slot with &&
    ) where (status <> 'cancelled'),
    constraint interview_candidate_free exclude using gist (
        candidate_id with =, slot with &&
    ) where (status <> 'cancelled')
);

create index interview_application_idx on interview (application_id);

create function interview_fill_candidate() returns trigger
language plpgsql
as $$
begin
    select candidate_id into strict new.candidate_id
    from application where application_id = new.application_id;
    return new;
end;
$$;

create trigger interview_fill_candidate
before insert or update of application_id on interview
for each row execute function interview_fill_candidate();

-- True when the whole slot is inside 08:00-18:00 London time on a working day.
create function within_uk_working_hours(p_slot tstzrange) returns boolean
language sql
stable
as $$
    select
        (lower(p_slot) at time zone 'Europe/London')::date
        = (upper(p_slot) at time zone 'Europe/London')::date
        and extract(isodow from lower(p_slot) at time zone 'Europe/London') < 6
        and (lower(p_slot) at time zone 'Europe/London')::time >= time '08:00'
        and (upper(p_slot) at time zone 'Europe/London')::time <= time '18:00'
        and not exists (
            select 1 from bank_holiday
            where holiday = (lower(p_slot) at time zone 'Europe/London')::date
        );
$$;

-- Books an interview. Moves a shortlisted application into the interview stage on the first
-- booking. Overlaps are left to the exclusion constraints (SQLSTATE 23P01), which are safe
-- under concurrency where a check-then-insert would not be.
create function schedule_interview(
    p_application_id bigint,
    p_interviewer_id bigint,
    p_starts_at timestamptz,
    p_minutes integer,
    p_kind interview_kind default 'video'
) returns bigint
language plpgsql
as $$
declare
    v_stage application_stage;
    v_slot tstzrange := tstzrange(
        p_starts_at, p_starts_at + make_interval(mins => p_minutes), '[)'
    );
    v_id bigint;
begin
    select stage into v_stage from application where application_id = p_application_id for update;
    if v_stage is null then
        raise exception 'application % not found', p_application_id using errcode = 'P0002';
    end if;
    if v_stage not in ('shortlisted', 'interview') then
        raise exception 'application % is %, interviews need a shortlisted candidate',
            p_application_id, v_stage using errcode = 'AT008';
    end if;
    if not within_uk_working_hours(v_slot) then
        raise exception 'interviews must be 08:00-18:00 UK time on a working day'
            using errcode = 'AT005';
    end if;
    if exists (
        select 1 from calendar_block
        where user_id = p_interviewer_id and during && v_slot
    ) then
        raise exception 'interviewer % is busy then', p_interviewer_id using errcode = '23P01';
    end if;

    insert into interview (application_id, candidate_id, interviewer_id, slot, kind)
    values (p_application_id, 0, p_interviewer_id, v_slot, p_kind)
    returning interview_id into v_id;

    if v_stage = 'shortlisted' then
        perform move_application(
            p_application_id, 'interview', 'interview booked'
        );
    end if;
    return v_id;
end;
$$;

-- Start times on one day when every listed interviewer (and, optionally, the candidate) is
-- free for p_minutes, stepping every p_step minutes through 09:00-17:30 London time.
create function free_slots(
    p_interviewers bigint [],
    p_day date,
    p_minutes integer default 60,
    p_candidate_id bigint default null,
    p_step integer default 30
) returns table (slot tstzrange)
language sql
stable
as $$
    with starts as (
        select
            tstzrange(
                t.local_start at time zone 'Europe/London',
                (t.local_start + make_interval(mins => p_minutes)) at time zone 'Europe/London',
                '[)'
            ) as slot
        from generate_series(
            p_day + time '09:00',
            p_day + time '17:30' - make_interval(mins => p_minutes),
            make_interval(mins => p_step)
        ) as t (local_start)
    )

    select s.slot
    from starts as s
    where
        within_uk_working_hours(s.slot)
        and not exists (
            select 1 from interview as i
            where
                i.status <> 'cancelled'
                and i.slot && s.slot
                and (i.interviewer_id = any(p_interviewers) or i.candidate_id = p_candidate_id)
        )
        and not exists (
            select 1 from calendar_block as b
            where b.user_id = any(p_interviewers) and b.during && s.slot
        )
    order by lower(s.slot);
$$;

-- Scorecards: one score per criterion per interview, only once the interview has happened.
create table scorecard (
    interview_id bigint not null references interview (interview_id),
    criterion text not null check (criterion in (
        'technical', 'communication', 'problem_solving', 'values', 'experience'
    )),
    score smallint not null check (score between 1 and 4),
    notes text,
    primary key (interview_id, criterion)
);

create function scorecard_requires_completed() returns trigger
language plpgsql
as $$
begin
    if not exists (
        select 1 from interview where interview_id = new.interview_id and status = 'completed'
    ) then
        raise exception 'scores can only be recorded for a completed interview'
            using errcode = 'AT008';
    end if;
    return new;
end;
$$;

create trigger scorecard_requires_completed
before insert or update on scorecard
for each row execute function scorecard_requires_completed();

-- Per application: mean score and how much interviewers disagreed (a panel with a spread of
-- 2+ points on the same criterion should talk before deciding).
create view application_scores as
select
    i.application_id,
    count(distinct i.interview_id) as interviews_scored,
    round(avg(s.score), 2) as mean_score,
    max(c.spread) as max_criterion_spread,
    coalesce(max(c.spread) >= 2, false) as needs_calibration
from interview as i
inner join scorecard as s on i.interview_id = s.interview_id
inner join lateral (
    select max(s2.score) - min(s2.score) as spread
    from interview as i2
    inner join scorecard as s2 on i2.interview_id = s2.interview_id
    where i2.application_id = i.application_id and s2.criterion = s.criterion
) as c on true
group by i.application_id;
