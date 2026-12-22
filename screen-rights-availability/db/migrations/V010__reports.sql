-- Rights sitting idle: owned, sellable and unsold over the next year, by territory and medium.
create function idle_rights(p_from date, p_days integer default 365) returns table (
    territory_code text, media_code text, works bigint, owned_days bigint, free_days bigint,
    idle_pct numeric
)
language sql
stable
as $$
    with span as (
        select datemultirange(daterange(p_from, p_from + p_days)) as days
    ),
    measured as (
        select
            r.country_id, r.media_id, r.work_id,
            (select coalesce(sum(upper(x) - lower(x)), 0) from unnest(r.owned * s.days) as x)
                as owned_days,
            (select coalesce(sum(upper(x) - lower(x)), 0) from unnest(r.exclusive_free * s.days) as x)
                as free_days
        from rights_cell as r cross join span as s
    )
    select
        t.code, m.code, count(distinct d.work_id), sum(d.owned_days)::bigint,
        sum(d.free_days)::bigint,
        round(100.0 * sum(d.free_days) / nullif(sum(d.owned_days), 0), 1)
    from measured as d
    join territory as t on t.territory_id = d.country_id
    join media as m using (media_id)
    where d.owned_days > 0
    group by grouping sets ((t.code, m.code), (m.code), ())
    order by t.code nulls first, m.code nulls first;
$$;

-- Licences about to end, and whether the rights behind them last long enough to offer a renewal.
create function renewals_due(
    p_from date, p_within_days integer, p_term_days integer
) returns table (
    deal_id integer, licensee_name text, title text, media_code text, ends_on date,
    countries bigint, renewable_countries bigint
)
language sql
stable
as $$
    select
        c.deal_id, l.licensee_name, w.title, m.code, upper(c.period) - 1, count(*),
        count(*) filter (
            where r.shared_free @> daterange(upper(c.period), upper(c.period) + p_term_days)
        )
    from claim as c
    join deal as d on d.deal_id = c.deal_id and d.status = 'signed'
    join licensee as l using (licensee_id)
    join work as w using (work_id)
    join media as m using (media_id)
    left join rights_cell as r using (work_id, country_id, media_id)
    where c.kind <> 'holdback'
      and upper(c.period) between p_from and p_from + p_within_days
    group by c.deal_id, l.licensee_name, w.title, m.code, upper(c.period)
    order by upper(c.period), c.deal_id, m.code;
$$;

-- Everything that should always be empty. Tests and the nightly job read it.
create view integrity_error as
select
    'grid differs from its sources' as problem,
    coalesce(r.work_id, n.work_id) as work_id
from rights_cell as r
full join
    computed_cells(
        array(
            select w.work_id from work as w
            where w.kind <> 'series'
        )
    ) as n
    on
        r.work_id = n.work_id
        and r.country_id = n.country_id
        and r.media_id = n.media_id
where
    (r.owned, r.shared_free, r.exclusive_free)
    is distinct from (n.owned, n.shared_free, n.exclusive_free)
union all
select
    'licence without rights behind it' as problem,
    c.work_id
from claim as c
left join rights_cell as r
    on
        c.work_id = r.work_id
        and c.country_id = r.country_id
        and c.media_id = r.media_id
where c.kind <> 'holdback' and not coalesce(c.period <@ r.owned, false)
union all
select
    'claims on a deal that is not live' as problem,
    c.work_id
from claim as c
inner join deal as d on c.deal_id = d.deal_id
where d.status not in ('offered', 'signed', 'terminated')
union all
select
    'receipt not fully shared out' as problem,
    null as work_id
from receipt as r
left join receipt_share as s on r.receipt_id = s.receipt_id
group by r.receipt_id, r.amount_pence
having r.amount_pence is distinct from sum(s.amount_pence);
