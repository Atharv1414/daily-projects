-- Donations, range-partitioned by month on the date received. Most queries are "this year" or
-- "this claim period", so partition pruning skips years of history; old partitions can be detached
-- and archived once HMRC's six-year record-keeping period has passed.

create table donation (
    donation_id bigint generated always as identity,
    charity_id bigint not null,
    supporter_id bigint,
    campaign_id bigint,
    fund_id bigint,
    page_id bigint,
    received_on date not null,
    amount_pence bigint not null check (amount_pence > 0 and amount_pence <= 100000000),
    method text not null check (
        method in ('card', 'direct_debit', 'cash', 'cheque', 'payroll_giving', 'bank_transfer')
    ),
    -- Value of anything the donor got back (event tickets, a mug). Large benefits void Gift Aid.
    benefit_pence bigint not null default 0 check (benefit_pence >= 0),
    -- Gift Aid needs the donor's own money: not a collection on others' behalf, not a company's.
    is_own_money boolean not null default true,
    gift_aid_status text not null default 'pending' check (
        gift_aid_status in (
            'pending', 'eligible', 'ineligible', 'claimed', 'gasds', 'gasds_claimed'
        )
    ),
    gift_aid_reason text,
    claim_id bigint,
    refunded_at timestamptz,
    created_at timestamptz not null default now(),
    primary key (donation_id, received_on),
    foreign key (charity_id, supporter_id) references supporter (charity_id, supporter_id),
    foreign key (charity_id, campaign_id) references campaign (charity_id, campaign_id),
    foreign key (charity_id, fund_id) references fund (charity_id, fund_id),
    foreign key (charity_id, page_id) references fundraising_page (charity_id, page_id),
    check (benefit_pence < amount_pence)
) partition by range (received_on);

create table donation_default partition of donation default;

-- Creates any missing monthly partitions between two dates. Safe to run repeatedly.
create function ensure_donation_partitions(p_from date, p_to date) returns integer
language plpgsql
as $$
declare
    v_month date := date_trunc('month', p_from)::date;
    v_name text;
    v_created integer := 0;
begin
    while v_month <= p_to loop
        v_name := format('donation_y%sm%s', to_char(v_month, 'YYYY'), to_char(v_month, 'MM'));
        if to_regclass(v_name) is null then
            execute format(
                'create table %I partition of donation for values from (%L) to (%L)',
                v_name, v_month, (v_month + interval '1 month')::date
            );
            v_created := v_created + 1;
        end if;
        v_month := (v_month + interval '1 month')::date;
    end loop;
    return v_created;
end;
$$;

do $$
begin
    perform ensure_donation_partitions('2020-01-01', '2026-12-01');
end;
$$;

-- Indexes on the parent cascade to every partition, present and future.
create index donation_supporter_idx on donation (charity_id, supporter_id, received_on);
create index donation_campaign_idx on donation (charity_id, campaign_id, received_on);
create index donation_pending_idx on donation (charity_id, received_on)
where gift_aid_status in ('pending', 'eligible', 'gasds');

-- A unique constraint on a partitioned table must include the partition key, which would let
-- the same idempotency key be reused on a different date. So keys live in their own table.
create table donation_intake (
    charity_id bigint not null references charity,
    idempotency_key text not null check (length(idempotency_key) between 1 and 80),
    donation_id bigint not null,
    received_on date not null,
    amount_pence bigint not null,
    created_at timestamptz not null default now(),
    primary key (charity_id, idempotency_key)
);

-- Records a donation exactly once per idempotency key. A replay with the same amount returns the
-- original id; a replay with a different amount is a client bug and is refused.
create function record_donation(
    p_charity_id bigint,
    p_idempotency_key text,
    p_supporter_id bigint,
    p_amount_pence bigint,
    p_method text,
    p_received_on date,
    p_campaign_id bigint default null,
    p_benefit_pence bigint default 0,
    p_page_id bigint default null
) returns bigint
language plpgsql
as $$
declare
    v_existing donation_intake;
    v_id bigint;
begin
    -- The key row is inserted first, so two concurrent calls serialise on its primary key.
    insert into donation_intake (charity_id, idempotency_key, donation_id, received_on, amount_pence)
    values (p_charity_id, p_idempotency_key, 0, p_received_on, p_amount_pence)
    on conflict do nothing;

    if not found then
        select * into v_existing
        from donation_intake
        where charity_id = p_charity_id and idempotency_key = p_idempotency_key;
        if v_existing.amount_pence <> p_amount_pence or v_existing.received_on <> p_received_on then
            raise exception 'idempotency key % was used for a different donation', p_idempotency_key
                using errcode = '23505';
        end if;
        return v_existing.donation_id;
    end if;

    insert into donation (
        charity_id, supporter_id, campaign_id, page_id, received_on, amount_pence, method, benefit_pence
    )
    values (
        p_charity_id, p_supporter_id, p_campaign_id, p_page_id, p_received_on, p_amount_pence, p_method,
        p_benefit_pence
    )
    returning donation_id into v_id;

    update donation_intake set donation_id = v_id
    where charity_id = p_charity_id and idempotency_key = p_idempotency_key;
    return v_id;
end;
$$;

-- HMRC's donor benefit limits: 25% of gifts up to £100, £25 for gifts up to £1,000,
-- and 5% of larger gifts capped at £2,500.
create function gift_aid_benefit_ok(p_amount_pence bigint, p_benefit_pence bigint) returns boolean
language sql
immutable
as $$
    select case
        when p_benefit_pence = 0 then true
        when p_amount_pence <= 10000 then p_benefit_pence * 4 <= p_amount_pence
        when p_amount_pence <= 100000 then p_benefit_pence <= 2500
        else p_benefit_pence <= least(p_amount_pence / 20, 250000)
    end
$$;

-- Decides Gift Aid status for pending donations, and records why. One pass, set-based.
create function classify_gift_aid(p_charity_id bigint, p_up_to date) returns integer
language plpgsql
as $$
declare
    v_count integer;
begin
    with decided as (
        select
            d.donation_id,
            d.received_on,
            case
                when d.refunded_at is not null then 'ineligible:refunded'
                when d.method = 'payroll_giving' then 'ineligible:payroll giving is already tax-relieved'
                when not d.is_own_money then 'ineligible:not the donor''s own money'
                when not gift_aid_benefit_ok(d.amount_pence, d.benefit_pence)
                    then 'ineligible:donor benefit over HMRC limit'
                when
                    s.supporter_id is not null
                    and s.erased_at is null
                    and s.house is not null
                    and s.postcode is not null
                    and gift_aid_covered(s.supporter_id, d.received_on)
                    then 'eligible:'
                -- Small cash gifts without a declaration can go under the Small Donations Scheme.
                when d.method = 'cash' and d.amount_pence <= 3000 then 'gasds:'
                when s.supporter_id is null then 'ineligible:anonymous'
                when s.house is null or s.postcode is null then 'ineligible:no address for claim'
                else 'ineligible:no declaration covers the date'
            end as outcome
        from donation as d
        left join supporter as s on d.supporter_id = s.supporter_id
        where
            d.charity_id = p_charity_id
            and d.gift_aid_status = 'pending'
            and d.received_on <= p_up_to
    )

    update donation as d
    set gift_aid_status = split_part(decided.outcome, ':', 1),
        gift_aid_reason = nullif(split_part(decided.outcome, ':', 2), '')
    from decided
    where d.donation_id = decided.donation_id and d.received_on = decided.received_on;

    get diagnostics v_count = row_count;
    return v_count;
end;
$$;
