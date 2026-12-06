-- Offers, placements, fees and the early-leaver rebate.

create type offer_status as enum ('extended', 'accepted', 'declined', 'withdrawn', 'expired');

create table offer (
    offer_id bigint generated always as identity primary key,
    application_id bigint not null references application (application_id),
    base_salary integer not null check (base_salary >= 10000),
    start_date date not null,
    status offer_status not null default 'extended',
    extended_at timestamptz not null,
    expires_at timestamptz not null,
    decided_at timestamptz,
    constraint offer_expiry_after_extension check (expires_at > extended_at),
    constraint offer_decided_when_final check ((status = 'extended') = (decided_at is null))
);

-- At most one live offer per application.
create unique index offer_one_live_uidx on offer (application_id) where status = 'extended';
create index offer_expiry_idx on offer (expires_at) where status = 'extended';

create table placement (
    placement_id bigint generated always as identity primary key,
    application_id bigint not null unique references application (application_id),
    requisition_id bigint not null references requisition (requisition_id),
    client_id bigint not null references client (client_id),
    candidate_id bigint not null references candidate (candidate_id),
    -- The recruiter credited with the fee: the candidate's owner at this client if there is
    -- one, otherwise the requisition owner.
    credited_to bigint not null references app_user (user_id),
    base_salary integer not null,
    fee_percent numeric(4, 2) not null,
    fee numeric(10, 2) generated always as (round(base_salary * fee_percent / 100, 2)) stored,
    start_date date not null,
    placed_at timestamptz not null,
    left_on date,
    rebate numeric(10, 2) not null default 0 check (rebate >= 0),
    constraint placement_rebate_not_above_fee check (
        rebate <= round(base_salary * fee_percent / 100, 2)
    ),
    constraint placement_left_after_start check (left_on is null or left_on >= start_date)
);

create index placement_client_idx on placement (client_id, placed_at);
create index placement_credit_idx on placement (credited_to, placed_at);

-- Extends an offer within the requisition's band (up to 10% above the top for exceptional
-- candidates) and moves the application to the offer stage.
create function extend_offer(
    p_application_id bigint,
    p_base_salary integer,
    p_start_date date,
    p_valid_days integer default 5,
    p_at timestamptz default clock_timestamp()
) returns bigint
language plpgsql
as $$
declare
    v_app application;
    v_req requisition;
    v_id bigint;
begin
    select * into v_app from application where application_id = p_application_id for update;
    if v_app.stage is distinct from 'interview' then
        raise exception 'offers need an interviewed candidate (application is %)', v_app.stage
            using errcode = 'AT008';
    end if;
    select * into v_req from requisition where requisition_id = v_app.requisition_id;
    if v_req.status <> 'open' then
        raise exception 'requisition % is %', v_req.requisition_id, v_req.status
            using errcode = 'AT002';
    end if;
    if p_base_salary < v_req.salary_min or p_base_salary > v_req.salary_max * 1.10 then
        raise exception 'salary % is outside the band % to % (+10%%)',
            p_base_salary, v_req.salary_min, v_req.salary_max using errcode = '22003';
    end if;
    if p_start_date < p_at::date then
        raise exception 'start date is in the past' using errcode = '22008';
    end if;

    insert into offer (application_id, base_salary, start_date, extended_at, expires_at)
    values (p_application_id, p_base_salary, p_start_date, p_at, p_at + make_interval(days => p_valid_days))
    returning offer_id into v_id;

    perform as_system(true);
    perform move_application(p_application_id, 'offer', 'offer extended', p_at);
    perform as_system(false);
    return v_id;
end;
$$;

-- Accepts an offer. The requisition row is locked first, so two candidates accepting the last
-- opening at the same moment are serialised and the second one gets AT006.
create function accept_offer(
    p_offer_id bigint,
    p_at timestamptz default clock_timestamp()
) returns bigint
language plpgsql
as $$
declare
    v_offer offer;
    v_app application;
    v_req requisition;
    v_fee_percent numeric;
    v_credit bigint;
    v_placement bigint;
    v_other record;
begin
    select a.* into v_app
    from application as a
    inner join offer as o on a.application_id = o.application_id
    where o.offer_id = p_offer_id;
    if not found then
        raise exception 'offer % not found', p_offer_id using errcode = 'P0002';
    end if;

    -- Lock order: requisition, then offer. Every writer uses the same order.
    select * into v_req from requisition where requisition_id = v_app.requisition_id for update;
    select * into v_offer from offer where offer_id = p_offer_id for update;

    if v_offer.status <> 'extended' then
        raise exception 'offer % is %', p_offer_id, v_offer.status using errcode = 'AT007';
    end if;
    if p_at > v_offer.expires_at then
        -- expire_offers() will mark it; raising here rolls back any change we made.
        raise exception 'offer % expired at %', p_offer_id, v_offer.expires_at using errcode = 'AT007';
    end if;
    if v_req.filled >= v_req.openings or v_req.status <> 'open' then
        raise exception 'requisition % has no openings left', v_req.requisition_id
            using errcode = 'AT006';
    end if;

    select c.fee_percent into v_fee_percent from client as c where c.client_id = v_req.client_id;
    select o.recruiter_id into v_credit
    from candidate_ownership as o
    where o.client_id = v_req.client_id and o.candidate_id = v_app.candidate_id and o.valid @> p_at::date;

    update offer set status = 'accepted', decided_at = p_at where offer_id = p_offer_id;

    insert into placement (
        application_id, requisition_id, client_id, candidate_id, credited_to,
        base_salary, fee_percent, start_date, placed_at
    )
    values (
        v_app.application_id, v_req.requisition_id, v_req.client_id, v_app.candidate_id,
        coalesce(v_credit, v_req.owner_id), v_offer.base_salary, v_fee_percent,
        v_offer.start_date, p_at
    )
    returning placement_id into v_placement;

    perform as_system(true);
    perform move_application(v_app.application_id, 'hired', 'offer accepted', p_at);

    update requisition
    set
        filled = filled + 1,
        status = case when filled + 1 = openings then 'filled'::requisition_status else status end
    where requisition_id = v_req.requisition_id;

    -- Last opening gone: withdraw other live offers and close the remaining applications.
    if v_req.filled + 1 = v_req.openings then
        update offer as o
        set status = 'withdrawn', decided_at = p_at
        from application as a
        where
            o.application_id = a.application_id
            and a.requisition_id = v_req.requisition_id
            and o.status = 'extended';

        for v_other in
            select application_id, stage_entered_at from application
            where
                requisition_id = v_req.requisition_id
                and stage not in ('hired', 'rejected', 'withdrawn')
            order by application_id
        loop
            perform move_application(
                v_other.application_id, 'rejected', 'position filled',
                greatest(p_at, v_other.stage_entered_at) + interval '1 second'
            );
        end loop;
    end if;
    perform as_system(false);
    return v_placement;
end;
$$;

create function decline_offer(
    p_offer_id bigint,
    p_at timestamptz default clock_timestamp()
) returns void
language plpgsql
as $$
declare
    v_offer offer;
begin
    select * into v_offer from offer where offer_id = p_offer_id for update;
    if v_offer.status is distinct from 'extended' then
        raise exception 'offer % is not live', p_offer_id using errcode = 'AT007';
    end if;
    update offer set status = 'declined', decided_at = p_at where offer_id = p_offer_id;
    perform move_application(v_offer.application_id, 'withdrawn', 'offer declined', p_at);
end;
$$;

-- Expires overdue offers (run by a scheduler). The applications go back to the candidate
-- as withdrawn. Returns how many offers expired.
create function expire_offers(p_at timestamptz default clock_timestamp()) returns integer
language plpgsql
as $$
declare
    v_offer offer;
    v_count integer := 0;
begin
    for v_offer in
        select * from offer
        where status = 'extended' and expires_at < p_at
        order by offer_id
        for update skip locked
    loop
        update offer set status = 'expired', decided_at = v_offer.expires_at
        where offer_id = v_offer.offer_id;
        perform move_application(
            v_offer.application_id, 'withdrawn', 'offer expired',
            greatest(v_offer.expires_at, (
                select stage_entered_at + interval '1 second' from application
                where application_id = v_offer.application_id
            ))
        );
        v_count := v_count + 1;
    end loop;
    return v_count;
end;
$$;

-- Rebate when a placed candidate leaves early: 100% of the fee within 4 weeks of starting,
-- 50% within 8 weeks, 25% within 12 weeks, nothing after.
create function rebate_rate(p_start date, p_left date) returns numeric
language sql
immutable
as $$
    select case
        when p_left - p_start < 28 then 1.00
        when p_left - p_start < 56 then 0.50
        when p_left - p_start < 84 then 0.25
        else 0
    end;
$$;

create function record_leaver(p_placement_id bigint, p_left_on date) returns numeric
language plpgsql
as $$
declare
    v_rebate numeric;
begin
    update placement
    set
        left_on = p_left_on,
        rebate = round(fee * rebate_rate(start_date, p_left_on), 2)
    where placement_id = p_placement_id and left_on is null
    returning rebate into v_rebate;
    if not found then
        raise exception 'placement % not found or leaver already recorded', p_placement_id
            using errcode = 'P0002';
    end if;
    return v_rebate;
end;
$$;
