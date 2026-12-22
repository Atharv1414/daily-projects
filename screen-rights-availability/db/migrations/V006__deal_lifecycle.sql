-- Moving a deal along: draft -> offered (held for a while) -> signed -> terminated, or dropped.

-- Creates a draft from JSON lines, using codes instead of ids:
--   {"work": 12, "territory": "NORDICS", "except": ["IS"], "media": "SVOD",
--    "from": "2027-01-01", "to": "2029-01-01", "exclusive": true, "fee_pence": 5000000,
--    "max_runs": 4, "run_days": 7,
--    "holdbacks": [{"media": "FREE", "days_before": 30, "days_after": 365}]}
-- "to" is the first day after the licence.
create function create_deal(p_licensee_id integer, p_sales_team text, p_lines jsonb)
returns integer
language plpgsql
as $$
declare
    v_deal_id integer;
    v_line_id integer;
    v_line jsonb;
begin
    if jsonb_typeof(p_lines) is distinct from 'array' or jsonb_array_length(p_lines) = 0 then
        raise exception 'a deal needs at least one line' using errcode = '22023';
    end if;
    insert into deal (licensee_id, sales_team) values (p_licensee_id, p_sales_team)
    returning deal_id into v_deal_id;
    for v_line in select * from jsonb_array_elements(p_lines) loop
        insert into deal_line (
            deal_id, work_id, territory_id, excluded_territories, media_id, period,
            is_exclusive, fee_pence, max_runs, run_days
        )
        values (
            v_deal_id,
            (v_line ->> 'work')::integer,
            territory_id_of(v_line ->> 'territory'),
            array(select territory_id_of(x)
                  from jsonb_array_elements_text(coalesce(v_line -> 'except', '[]')) as x),
            media_id_of(v_line ->> 'media'),
            daterange((v_line ->> 'from')::date, (v_line ->> 'to')::date),
            coalesce((v_line ->> 'exclusive')::boolean, false),
            coalesce((v_line ->> 'fee_pence')::bigint, 0),
            (v_line ->> 'max_runs')::integer,
            coalesce((v_line ->> 'run_days')::integer, 7)
        )
        returning line_id into v_line_id;
        insert into holdback (line_id, media_id, days_before_start, days_after_start)
        select v_line_id, media_id_of(h ->> 'media'),
               coalesce((h ->> 'days_before')::integer, 0), (h ->> 'days_after')::integer
        from jsonb_array_elements(coalesce(v_line -> 'holdbacks', '[]')) as h;
    end loop;
    return v_deal_id;
end;
$$;

-- Why a deal can't go ahead, in words a salesperson can act on. No rows means it can.
create function explain_conflicts(p_deal_id integer) returns table (
    reason text, work_id integer, media_code text, countries text, days daterange,
    other_deal_id integer
)
language sql
stable
as $$
    with wanted as (
        select * from proposed_claims(p_deal_id)
    ),
    problems as (
        select
            'we do not hold these rights' as reason,
            w.work_id, w.country_id, w.media_id, gap as days, null::integer as other_deal_id
        from wanted as w
        left join rights_cell as r using (work_id, country_id, media_id)
        cross join lateral unnest(
            datemultirange(w.period) - coalesce(r.owned, '{}'::datemultirange)
        ) as gap
        where w.kind <> 'holdback'
        union all
        select
            case
                when w.kind = 'holdback' then 'our holdback would break a licence already sold'
                when c.kind = 'holdback' then 'held back for another licensee'
                when c.kind = 'exclusive' then 'sold exclusively to another licensee'
                else 'exclusive wanted, but a shared licence is already sold'
            end,
            w.work_id, w.country_id, w.media_id, w.period * c.period, c.deal_id
        from wanted as w
        join claim as c
            on (c.work_id, c.country_id, c.media_id) = (w.work_id, w.country_id, w.media_id)
           and c.period && w.period
           and c.deal_id <> p_deal_id
           and c.clash_group
               <> case w.kind when 'shared' then 0 when 'holdback' then -1 else p_deal_id end
    )
    select
        p.reason, p.work_id, m.code,
        string_agg(distinct t.code, ' ' order by t.code),
        p.days, p.other_deal_id
    from problems as p
    join territory as t on t.territory_id = p.country_id
    join media as m using (media_id)
    group by p.reason, p.work_id, m.code, p.days, p.other_deal_id
    order by p.work_id, m.code, p.days, p.reason;
$$;

create function set_deal_status(
    p_deal_id integer, p_status deal_status, p_hold timestamptz,
    p_note text default null
) returns void
language plpgsql
as $$
begin
    perform set_config('rights.note', coalesce(p_note, ''), true);
    update deal set status = p_status, hold_until = p_hold where deal_id = p_deal_id;
    perform set_config('rights.note', '', true);
end;
$$;

-- Locks the deal, then its works (always in that order), and checks that the move is allowed.
create function open_deal(p_deal_id integer, p_allowed deal_status []) returns deal_status
language plpgsql
as $$
declare
    v_status deal_status;
begin
    select status into v_status from deal where deal_id = p_deal_id for update;
    if v_status is null then
        raise exception 'deal % not found', p_deal_id using errcode = 'P0002';
    end if;
    if not v_status = any (p_allowed) then
        raise exception 'deal % is %', p_deal_id, v_status using errcode = '55000';
    end if;
    perform lock_works(array(select work_id from deal_line where deal_id = p_deal_id));
    return v_status;
end;
$$;

-- Lets lapsed holds go. `skip locked` lets several workers share the job, and keeps it from
-- waiting on a deal that someone is signing at this moment.
create function expire_holds(p_now timestamptz default now(), p_limit integer default 100)
returns integer
language plpgsql
as $$
declare
    v_deal_id integer;
    v_expired integer := 0;
begin
    for v_deal_id in
        select deal_id from deal
        where status = 'offered' and hold_until <= p_now
        order by hold_until
        limit p_limit
        for update skip locked
    loop
        perform open_deal(v_deal_id, '{offered}');
        delete from claim where deal_id = v_deal_id;
        perform set_deal_status(v_deal_id, 'expired', null, 'hold lapsed');
        v_expired := v_expired + 1;
    end loop;
    return v_expired;
end;
$$;

-- Turns a draft into claims or raises, naming the first problem.
create function claim_rights(p_deal_id integer, p_now timestamptz) returns void
language plpgsql
as $$
declare
    v_problem record;
    v_lapsed integer;
begin
    -- A lapsed hold nobody has swept up yet must not block a live buyer. If its deal is locked,
    -- someone is dealing with it now. Waiting could deadlock, because they may want our works.
    for v_lapsed in
        select d.deal_id from deal as d
        where d.status = 'offered' and d.hold_until <= p_now
          and d.deal_id in (select x.other_deal_id from explain_conflicts(p_deal_id) as x)
        order by d.deal_id
        for update skip locked
    loop
        delete from claim where deal_id = v_lapsed;
        perform set_deal_status(v_lapsed, 'expired', null, 'hold lapsed');
    end loop;

    select * into v_problem from explain_conflicts(p_deal_id) limit 1;
    if found then
        raise exception 'work % in % (%): %',
            v_problem.work_id, v_problem.media_code, v_problem.countries, v_problem.reason
        using errcode = case when v_problem.other_deal_id is null then 'P0001' else '23P01' end,
              detail = format('%s to %s', lower(v_problem.days), upper(v_problem.days)),
              hint = 'select * from explain_conflicts(deal_id) lists every problem';
    end if;
    insert into claim (deal_id, line_id, work_id, country_id, media_id, period, kind)
    select p_deal_id, p.line_id, p.work_id, p.country_id, p.media_id, p.period, p.kind
    from proposed_claims(p_deal_id) as p;
end;
$$;

create function offer_deal(
    p_deal_id integer, p_hold_days integer default 14,
    p_now timestamptz default now()
) returns void
language plpgsql
as $$
begin
    if p_hold_days not between 1 and 90 then
        raise exception 'a hold lasts 1 to 90 days' using errcode = '22023';
    end if;
    perform open_deal(p_deal_id, '{draft}');
    perform claim_rights(p_deal_id, p_now);
    perform set_deal_status(p_deal_id, 'offered', p_now + make_interval(days => p_hold_days));
end;
$$;

create function sign_deal(p_deal_id integer, p_now timestamptz default now()) returns void
language plpgsql
as $$
declare
    v_hold timestamptz;
begin
    if open_deal(p_deal_id, '{draft,offered}') = 'draft' then
        perform claim_rights(p_deal_id, p_now);
    else
        select hold_until into v_hold from deal where deal_id = p_deal_id;
        if v_hold <= p_now then
            raise exception 'the hold on deal % lapsed on %', p_deal_id, v_hold::date
            using errcode = '55000', hint = 'make a new deal; the rights may still be free';
        end if;
    end if;
    perform set_deal_status(p_deal_id, 'signed', null);
end;
$$;

create function withdraw_deal(p_deal_id integer, p_note text default null) returns void
language plpgsql
as $$
begin
    perform open_deal(p_deal_id, '{draft,offered}');
    delete from claim where deal_id = p_deal_id;
    perform set_deal_status(p_deal_id, 'withdrawn', null, p_note);
end;
$$;

-- Ends a signed deal early. Days already used stay on record; the rest goes back on sale.
create function terminate_deal(p_deal_id integer, p_from date, p_note text) returns void
language plpgsql
as $$
declare
    v_before daterange := daterange(null, p_from);
begin
    if p_from is null or coalesce(trim(p_note), '') = '' then
        raise exception 'a termination needs a date and a reason' using errcode = '22023';
    end if;
    perform open_deal(p_deal_id, '{signed}');
    delete from claim where deal_id = p_deal_id and not period && v_before;
    update claim set period = period * v_before
    where deal_id = p_deal_id and not period <@ v_before;
    perform set_deal_status(p_deal_id, 'terminated', null, p_note);
end;
$$;

-- Moves the end of one line of a live deal, and its holdbacks with it.
create function change_line_end(p_line_id integer, p_new_end date) returns void
language plpgsql
as $$
declare
    v_deal_id integer;
begin
    select deal_id into v_deal_id from deal_line where line_id = p_line_id;
    if v_deal_id is null then
        raise exception 'line % not found', p_line_id using errcode = 'P0002';
    end if;
    perform open_deal(v_deal_id, '{offered,signed}');
    update deal_line set period = daterange(lower(period), p_new_end) where line_id = p_line_id;
    delete from claim where deal_id = v_deal_id;
    perform claim_rights(v_deal_id, now());
end;
$$;

-- Licences that would be left without rights behind them if an acquisition ended on p_new_end.
create function stranded_by(p_acquisition_id integer, p_new_end date) returns table (
    deal_id integer, line_id integer, work_id integer, country_id integer, media_id integer,
    uncovered datemultirange
)
language sql
stable
as $$
    with still_owned as (
        select w.work_id, c.country_id, m.media_id,
            range_agg(case when a.acquisition_id = p_acquisition_id
                           then a.period * daterange(null, p_new_end) else a.period end) as owned
        from acquisition as cut
        join work_leaf as cut_leaf on cut_leaf.ancestor_id = cut.work_id
        join work_leaf as w on w.work_id = cut_leaf.work_id
        join acquisition as a on a.work_id = w.ancestor_id
        join media_leaf as m on m.ancestor_id = a.media_id
        cross join lateral countries_in(a.territory_id, a.excluded_territories) as c (country_id)
        where cut.acquisition_id = p_acquisition_id
        group by w.work_id, c.country_id, m.media_id
    )
    select c.deal_id, c.line_id, c.work_id, c.country_id, c.media_id,
           datemultirange(c.period) - s.owned
    from claim as c
    join still_owned as s using (work_id, country_id, media_id)
    where c.kind <> 'holdback' and not c.period <@ s.owned;
$$;

-- Shortens an acquisition. Refuses to pull rights out from under a licence unless told to.
create function end_acquisition(
    p_acquisition_id integer, p_new_end date,
    p_force boolean default false
) returns integer
language plpgsql
as $$
declare
    v_stranded integer;
    v_work_id integer;
begin
    select work_id into v_work_id from acquisition where acquisition_id = p_acquisition_id;
    if v_work_id is null then
        raise exception 'acquisition % not found', p_acquisition_id using errcode = 'P0002';
    end if;
    perform lock_works(array[v_work_id]);
    select count(distinct line_id) into v_stranded from stranded_by(p_acquisition_id, p_new_end);
    if v_stranded > 0 and not p_force then
        raise exception '% licence(s) sold beyond % depend on this acquisition',
            v_stranded, p_new_end using errcode = 'P0001';
    end if;
    update acquisition set period = daterange(lower(period), p_new_end)
    where acquisition_id = p_acquisition_id;
    return v_stranded;
end;
$$;
