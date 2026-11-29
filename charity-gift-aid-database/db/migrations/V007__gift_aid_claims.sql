-- Gift Aid claims. Building a claim is the step most likely to go wrong under concurrency: two
-- finance staff pressing "build claim" at once must not claim the same donation twice. A
-- transaction-scoped advisory lock per charity serialises builds without blocking anything else.

create table gift_aid_claim (
    claim_id bigint generated always as identity primary key,
    charity_id bigint not null references charity,
    period_end date not null,
    status text not null default 'draft' check (status in ('draft', 'submitted', 'accepted')),
    gift_aid_donations_pence bigint not null default 0,
    gift_aid_reclaim_pence bigint not null default 0,
    gasds_donations_pence bigint not null default 0,
    gasds_reclaim_pence bigint not null default 0,
    adjustments_pence bigint not null default 0,
    created_by text not null default current_actor(),
    created_at timestamptz not null default now(),
    unique (charity_id, claim_id)
);

create table gift_aid_claim_line (
    claim_id bigint not null references gift_aid_claim on delete cascade,
    line_no integer not null,
    supporter_id bigint,
    title text,
    first_name text,
    last_name text,
    house text,
    postcode text,
    is_aggregated boolean not null default false,
    donation_date date not null,
    donation_count integer not null check (donation_count > 0),
    amount_pence bigint not null check (amount_pence > 0),
    primary key (claim_id, line_no),
    -- HMRC: aggregated lines hold gifts of £20 or less and may not exceed £1,000 each.
    check (not is_aggregated or amount_pence <= 100000),
    check (is_aggregated or supporter_id is not null)
);

-- A refund after a gift was claimed means repaying the tax: recorded here, netted off next claim.
create table gift_aid_adjustment (
    adjustment_id bigint generated always as identity primary key,
    charity_id bigint not null references charity,
    donation_id bigint not null,
    amount_pence bigint not null check (amount_pence < 0),
    reason text not null,
    applied_claim_id bigint references gift_aid_claim,
    created_at timestamptz not null default now()
);

-- Tax reclaimable at the 20% basic rate: 20/80 of the gift, i.e. 25p per £1, rounded down.
create function gift_aid_reclaim(p_amount_pence bigint) returns bigint
language sql
immutable
as $$
    select p_amount_pence / 4
$$;

create function build_gift_aid_claim(p_charity_id bigint, p_period_end date) returns bigint
language plpgsql
as $$
declare
    v_claim bigint;
    v_gasds_cap constant bigint := 800000;  -- £8,000 of small donations per tax year
    v_tax_year_start date;
    v_gasds_used bigint;
begin
    perform pg_advisory_xact_lock(hashtextextended('gift_aid_claim', p_charity_id));
    perform classify_gift_aid(p_charity_id, p_period_end);

    -- The Small Donations Scheme runs per tax year (6 April to 5 April).
    v_tax_year_start := make_date(
        extract(year from p_period_end)::integer - case when p_period_end < make_date(
            extract(year from p_period_end)::integer, 4, 6
        ) then 1 else 0 end,
        4, 6
    );
    -- Nothing claimable means no claim: an empty claim would still have to be filed and reviewed.
    if not exists (
        select 1 from donation
        where
            charity_id = p_charity_id and claim_id is null
            and (
                gift_aid_status = 'eligible'
                and received_on <= p_period_end
                and received_on > p_period_end - interval '4 years'
                or gift_aid_status = 'gasds' and received_on between v_tax_year_start and p_period_end
            )
    ) and not exists (
        select 1 from gift_aid_adjustment where charity_id = p_charity_id and applied_claim_id is null
    ) then
        return null;
    end if;

    insert into gift_aid_claim (charity_id, period_end) values (p_charity_id, p_period_end)
    returning claim_id into v_claim;

    -- Gifts over £20 are listed one per line; HMRC only accepts gifts made in the last four years.
    -- Gifts of £20 or less are packed greedily into aggregated lines of at most £1,000.
    with recursive eligible as (
        select
            d.donation_id,
            d.received_on,
            d.supporter_id,
            d.amount_pence,
            d.amount_pence <= 2000 as is_small
        from donation as d
        where
            d.charity_id = p_charity_id
            and d.gift_aid_status = 'eligible'
            and d.claim_id is null
            and d.received_on <= p_period_end
            and d.received_on > p_period_end - interval '4 years'
    ),

    small as (
        select
            e.donation_id,
            e.received_on,
            e.amount_pence,
            row_number() over (order by e.received_on, e.donation_id) as rn
        from eligible as e
        where e.is_small
    ),

    packed as (
        select s.rn, s.amount_pence, s.received_on, 1 as bin, s.amount_pence as bin_total
        from small as s
        where s.rn = 1
        union all
        select
            s.rn,
            s.amount_pence,
            s.received_on,
            case when p.bin_total + s.amount_pence > 100000 then p.bin + 1 else p.bin end,
            case when p.bin_total + s.amount_pence > 100000 then s.amount_pence
                else p.bin_total + s.amount_pence end
        from packed as p
        inner join small as s on s.rn = p.rn + 1
    ),

    lines as (
        select
            e.supporter_id,
            false as is_aggregated,
            e.received_on as donation_date,
            1 as donation_count,
            e.amount_pence
        from eligible as e
        where not e.is_small
        union all
        select
            null,
            true,
            max(p.received_on),
            count(*)::integer,
            sum(p.amount_pence)::bigint
        from packed as p
        group by p.bin
    )

    insert into gift_aid_claim_line (
        claim_id, line_no, supporter_id, title, first_name, last_name, house, postcode,
        is_aggregated, donation_date, donation_count, amount_pence
    )
    select
        v_claim,
        row_number() over (order by l.is_aggregated, l.donation_date, l.supporter_id),
        l.supporter_id,
        s.title,
        s.first_name,
        s.last_name,
        s.house,
        s.postcode,
        l.is_aggregated,
        l.donation_date,
        l.donation_count,
        l.amount_pence
    from lines as l
    left join supporter as s on l.supporter_id = s.supporter_id;

    update donation
    set gift_aid_status = 'claimed', claim_id = v_claim
    where
        charity_id = p_charity_id
        and gift_aid_status = 'eligible'
        and claim_id is null
        and received_on <= p_period_end
        and received_on > p_period_end - interval '4 years';

    -- Small Donations Scheme: cash gifts of £30 or less, up to the cap for the tax year.
    select coalesce(sum(gasds_donations_pence), 0) into v_gasds_used
    from gift_aid_claim
    where charity_id = p_charity_id and period_end >= v_tax_year_start and claim_id <> v_claim;

    with ranked as (
        select
            d.donation_id,
            d.received_on,
            sum(d.amount_pence) over (order by d.received_on, d.donation_id) as running
        from donation as d
        where
            d.charity_id = p_charity_id
            and d.gift_aid_status = 'gasds'
            and d.claim_id is null
            and d.received_on between v_tax_year_start and p_period_end
    )

    update donation as d
    set gift_aid_status = 'gasds_claimed', claim_id = v_claim
    from ranked
    where
        d.donation_id = ranked.donation_id
        and d.received_on = ranked.received_on
        and ranked.running + v_gasds_used <= v_gasds_cap;

    update gift_aid_adjustment set applied_claim_id = v_claim
    where charity_id = p_charity_id and applied_claim_id is null;

    update gift_aid_claim as c
    set gift_aid_donations_pence = totals.ga,
        gift_aid_reclaim_pence = gift_aid_reclaim(totals.ga),
        gasds_donations_pence = totals.gasds,
        gasds_reclaim_pence = gift_aid_reclaim(totals.gasds),
        adjustments_pence = (
            select coalesce(sum(a.amount_pence), 0) from gift_aid_adjustment as a
            where a.applied_claim_id = v_claim
        )
    from (
        select
            coalesce(sum(d.amount_pence) filter (where d.gift_aid_status = 'claimed'), 0)::bigint as ga,
            coalesce(sum(d.amount_pence) filter (where d.gift_aid_status = 'gasds_claimed'), 0)::bigint
            as gasds
        from donation as d
        where d.claim_id = v_claim
    ) as totals
    where c.claim_id = v_claim;

    return v_claim;
end;
$$;

-- Refunds a donation. If its Gift Aid was already claimed, the tax is owed back to HMRC.
create function refund_donation(p_donation_id bigint, p_reason text) returns void
language plpgsql
as $$
declare
    v_donation donation;
begin
    select * into v_donation from donation where donation_id = p_donation_id for update;
    if v_donation.donation_id is null then
        raise exception 'donation % not found', p_donation_id using errcode = 'P0002';
    end if;
    if v_donation.refunded_at is not null then
        return;
    end if;

    update donation set refunded_at = now()
    where donation_id = p_donation_id and received_on = v_donation.received_on;

    if v_donation.gift_aid_status = 'claimed' then
        insert into gift_aid_adjustment (charity_id, donation_id, amount_pence, reason)
        values (v_donation.charity_id, p_donation_id, -gift_aid_reclaim(v_donation.amount_pence), p_reason);
    elsif v_donation.gift_aid_status in ('pending', 'eligible', 'gasds') then
        update donation set gift_aid_status = 'ineligible', gift_aid_reason = 'refunded'
        where donation_id = p_donation_id and received_on = v_donation.received_on;
    end if;
end;
$$;
