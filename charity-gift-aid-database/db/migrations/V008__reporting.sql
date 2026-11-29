-- Reporting: a materialised daily summary for dashboards, plus the fundraising questions every
-- charity asks: who lapsed (LYBUNT/SYBUNT), are new donors retained, who gives every month,
-- and how much has each team raised including its sub-teams.

-- Daily totals per campaign. Refreshed concurrently, so dashboards never see an empty view.
create materialized view campaign_daily as
select
    d.charity_id,
    -- Concurrent refresh needs a unique index on plain columns, so "no campaign" becomes 0.
    d.received_on,
    coalesce(d.campaign_id, 0) as campaign_key,
    count(*) as gifts,
    count(distinct d.supporter_id) as donors,
    sum(d.amount_pence) as amount_pence,
    sum(gift_aid_reclaim(d.amount_pence)) filter (
        where d.gift_aid_status in ('eligible', 'claimed')
    ) as gift_aid_pence
from donation as d
where d.refunded_at is null
group by d.charity_id, coalesce(d.campaign_id, 0), d.received_on
with no data;

create unique index campaign_daily_uq on campaign_daily (charity_id, campaign_key, received_on);

create function refresh_reporting(p_concurrently boolean default true) returns void
language plpgsql
as $$
begin
    if p_concurrently and exists (
        select 1 from pg_matviews where matviewname = 'campaign_daily' and ispopulated
    ) then
        refresh materialized view concurrently campaign_daily;
    else
        refresh materialized view campaign_daily;
    end if;
end;
$$;

-- First day of the accounting year containing a date, for a charity whose year ends in a month.
create function financial_year_start(p_on date, p_year_end_month smallint) returns date
language sql
immutable
as $$
    select (
        date_trunc('month', p_on)
        - make_interval(months => ((extract(month from p_on)::integer - p_year_end_month - 1 + 12) % 12))
    )::date
$$;

-- LYBUNT: gave Last Year But Unfortunately Not This year. SYBUNT: gave Some Year, not this or last.
create function lapsed_supporters(p_charity_id bigint, p_as_of date)
returns table (
    supporter_id bigint,
    segment text,
    last_gift_on date,
    lifetime_pence bigint,
    last_year_pence bigint
)
language sql
stable
as $$
    with bounds as (
        select
            financial_year_start(p_as_of, c.year_end_month) as this_year,
            (financial_year_start(p_as_of, c.year_end_month) - interval '1 year')::date as last_year
        from charity as c
        where c.charity_id = p_charity_id
    ),

    per_supporter as (
        select
            d.supporter_id,
            max(d.received_on) as last_gift_on,
            sum(d.amount_pence)::bigint as lifetime_pence,
            coalesce(sum(d.amount_pence) filter (
                where d.received_on >= b.last_year and d.received_on < b.this_year
            ), 0)::bigint as last_year_pence,
            bool_or(d.received_on >= b.this_year) as gave_this_year,
            bool_or(d.received_on >= b.last_year and d.received_on < b.this_year) as gave_last_year
        from donation as d
        cross join bounds as b
        where
            d.charity_id = p_charity_id
            and d.supporter_id is not null
            and d.refunded_at is null
            and d.received_on <= p_as_of
        group by d.supporter_id
    )

    select
        p.supporter_id,
        case when p.gave_last_year then 'LYBUNT' else 'SYBUNT' end,
        p.last_gift_on,
        p.lifetime_pence,
        p.last_year_pence
    from per_supporter as p
    where not p.gave_this_year
    order by p.last_year_pence desc, p.lifetime_pence desc
$$;

-- New-donor retention by cohort: of the people whose first gift was in year N, the share who
-- gave again in each later year.
create function donor_retention(p_charity_id bigint)
returns table (
    cohort_year integer, years_later integer, donors bigint, retained bigint, rate numeric
)
language sql
stable
as $$
    with gifts as (
        select distinct
            d.supporter_id,
            extract(year from d.received_on)::integer as gift_year
        from donation as d
        where d.charity_id = p_charity_id and d.supporter_id is not null and d.refunded_at is null
    ),

    cohorts as (
        select
            g.supporter_id,
            min(g.gift_year) as cohort_year
        from gifts as g
        group by g.supporter_id
    ),

    sizes as (
        select
            c.cohort_year,
            count(*) as donors
        from cohorts as c
        group by c.cohort_year
    )

    select
        c.cohort_year,
        g.gift_year - c.cohort_year as years_later,
        s.donors,
        count(*) as retained,
        round(count(*)::numeric / s.donors, 3) as rate
    from cohorts as c
    inner join gifts as g on c.supporter_id = g.supporter_id
    inner join sizes as s on c.cohort_year = s.cohort_year
    group by c.cohort_year, g.gift_year, s.donors
    order by c.cohort_year, years_later
$$;

-- Gaps and islands: runs of consecutive calendar months with at least one gift.
create function giving_streaks(p_charity_id bigint, p_min_months integer default 3)
returns table (
    supporter_id bigint, streak_start date, streak_end date, months integer, amount_pence bigint
)
language sql
stable
as $$
    with months as (
        select
            d.supporter_id,
            date_trunc('month', d.received_on)::date as gift_month,
            sum(d.amount_pence)::bigint as amount_pence
        from donation as d
        where d.charity_id = p_charity_id and d.supporter_id is not null and d.refunded_at is null
        group by d.supporter_id, date_trunc('month', d.received_on)
    ),

    islands as (
        select
            m.supporter_id,
            m.gift_month,
            m.amount_pence,
            -- Consecutive months share the same (month index - row number) value.
            (extract(year from m.gift_month) * 12 + extract(month from m.gift_month))::integer
            - row_number() over (partition by m.supporter_id order by m.gift_month)::integer as island
        from months as m
    )

    select
        i.supporter_id,
        min(i.gift_month),
        (max(i.gift_month) + interval '1 month' - interval '1 day')::date,
        count(*)::integer,
        sum(i.amount_pence)::bigint
    from islands as i
    group by i.supporter_id, i.island
    having count(*) >= p_min_months
    order by count(*) desc, i.supporter_id
$$;

-- Income by campaign and method with subtotals and a grand total in one pass.
create function income_summary(p_charity_id bigint, p_from date, p_to date)
returns table (
    campaign text, method text, gifts bigint, amount_pence bigint, gift_aid_pence bigint, level text
)
language sql
stable
as $$
    select
        coalesce(c.code, case when grouping(c.code) = 0 then '(none)' end),
        d.method,
        count(*),
        sum(d.amount_pence)::bigint,
        coalesce(sum(gift_aid_reclaim(d.amount_pence)) filter (
            where d.gift_aid_status in ('eligible', 'claimed')
        ), 0)::bigint,
        case
            when grouping(c.code, d.method) = 3 then 'total'
            when grouping(d.method) = 1 then 'campaign'
            else 'detail'
        end
    from donation as d
    left join campaign as c on d.campaign_id = c.campaign_id
    where
        d.charity_id = p_charity_id
        and d.received_on between p_from and p_to
        and d.refunded_at is null
    group by rollup (c.code, d.method)
    order by grouping(c.code), c.code, grouping(d.method), d.method
$$;

-- Each team's own total plus everything raised by teams beneath it, however deep.
create function team_totals(p_charity_id bigint)
returns table (team_id bigint, name text, depth integer, own_pence bigint, total_pence bigint)
language sql
stable
as $$
    with recursive tree as (
        select
            t.team_id as root_id,
            t.team_id,
            0 as depth
        from fundraising_team as t
        where t.charity_id = p_charity_id
        union all
        select
            tr.root_id,
            child.team_id,
            tr.depth + 1
        from tree as tr
        inner join fundraising_team as child on tr.team_id = child.parent_team_id
    ),

    own as (
        select
            p.team_id,
            sum(d.amount_pence)::bigint as amount_pence
        from donation as d
        inner join fundraising_page as p on d.page_id = p.page_id
        where d.charity_id = p_charity_id and d.refunded_at is null
        group by p.team_id
    ),

    levels as (
        select
            tr.team_id,
            max(tr.depth) as depth
        from tree as tr
        group by tr.team_id
    )

    select
        t.team_id,
        t.name,
        l.depth,
        coalesce(o.amount_pence, 0),
        coalesce(sum(od.amount_pence), 0)::bigint
    from fundraising_team as t
    inner join levels as l on t.team_id = l.team_id
    inner join tree as tr on t.team_id = tr.root_id
    left join own as o on t.team_id = o.team_id
    left join own as od on tr.team_id = od.team_id
    where t.charity_id = p_charity_id
    group by t.team_id, t.name, l.depth, o.amount_pence
    order by coalesce(sum(od.amount_pence), 0) desc
$$;
