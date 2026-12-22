-- Broadcasters report what they showed. Television licences allow a number of runs, and a run is
-- one transmission plus any repeats within run_days of it.
create table transmission (
    licensee_id integer not null references licensee (licensee_id),
    report_ref text not null,
    work_id integer not null references work (work_id),
    country_id integer not null references territory (territory_id),
    media_id integer not null references media (media_id),
    shown_at timestamptz not null,
    -- The licence it was shown under. Null means nobody can find one.
    line_id integer references deal_line (line_id),
    primary key (shown_at, licensee_id, report_ref)
) partition by range (shown_at);
create index transmission_line_idx on transmission (line_id, work_id, country_id, shown_at);

create table transmission_early partition of transmission
for values from (minvalue) to ('2026-01-01 00:00+00');
create table transmission_2026 partition of transmission
for values from ('2026-01-01 00:00+00') to ('2027-01-01 00:00+00');
create table transmission_2027 partition of transmission
for values from ('2027-01-01 00:00+00') to ('2028-01-01 00:00+00');
create table transmission_later partition of transmission
for values from ('2028-01-01 00:00+00') to (maxvalue);

-- A broadcast day runs from 6am local time, so a film at 1am belongs to the evening before. On the
-- last night of a licence that is the difference between legal and not.
create function broadcast_day(p_shown_at timestamptz, p_time_zone text) returns date
language sql
stable
as $$
    select ((p_shown_at at time zone p_time_zone) - interval '6 hours')::date;
$$;

create function licence_for(
    p_licensee_id integer, p_work_id integer, p_country_id integer, p_media_id integer, p_day date
) returns integer
language sql
stable
as $$
    select c.line_id
    from claim as c
    join deal as d using (deal_id)
    where (c.work_id, c.country_id, c.media_id) = (p_work_id, p_country_id, p_media_id)
      and c.kind <> 'holdback'
      and c.period @> p_day
      and d.licensee_id = p_licensee_id
      and d.status in ('signed', 'terminated')
    order by upper(c.period), c.line_id
    limit 1;
$$;

-- Loads a report. Sending the same report twice changes nothing.
create function report_transmissions(p_licensee_id integer, p_rows jsonb) returns table (
    loaded integer, repeated integer, unlicensed integer
)
language sql
as $$
    with sent as (
        select
            r.ref, r.work, t.territory_id as country_id, m.media_id, r.shown_at,
            licence_for(p_licensee_id, r.work, t.territory_id, m.media_id,
                        broadcast_day(r.shown_at, t.time_zone)) as line_id
        from jsonb_to_recordset(p_rows)
            as r (ref text, work integer, country text, media text, shown_at timestamptz)
        left join territory as t on t.code = r.country and t.time_zone is not null
        left join media as m on m.code = r.media
    ),
    added as (
        insert into transmission
            (licensee_id, report_ref, work_id, country_id, media_id, shown_at, line_id)
        select p_licensee_id, ref, work, country_id, media_id, shown_at, line_id
        from sent
        on conflict do nothing
        returning line_id
    )
    select
        count(*)::integer,
        ((select count(*) from sent) - count(*))::integer,
        count(*) filter (where line_id is null)::integer
    from added;
$$;

-- Deals get signed late and dates get changed. Matches older reports against today's licences.
create function rematch_transmissions(p_work_id integer) returns integer
language plpgsql
as $$
declare
    v_changed integer;
begin
    update transmission as x
    set line_id = n.line_id
    from (
        select x2.shown_at, x2.licensee_id, x2.report_ref,
               licence_for(x2.licensee_id, x2.work_id, x2.country_id, x2.media_id,
                           broadcast_day(x2.shown_at, t.time_zone)) as line_id
        from transmission as x2
        join territory as t on t.territory_id = x2.country_id
        where x2.work_id = p_work_id
    ) as n
    where (x.shown_at, x.licensee_id, x.report_ref) = (n.shown_at, n.licensee_id, n.report_ref)
      and x.line_id is distinct from n.line_id;
    get diagnostics v_changed = row_count;
    return v_changed;
end;
$$;

-- Runs, one row each, counted for every film or season in every country. A new run begins at the
-- first showing after the last run's window closes. Where that is depends on where the last run
-- began, so a window function can't do it: comparing each showing with the one before would merge a
-- weekly repeat into one endless run.
create view licence_run as
with recursive run as (
    select
        l.line_id,
        f.work_id,
        f.country_id,
        1 as run_number,
        f.first_shown as started_at,
        l.run_days
    from deal_line as l
    cross join
        lateral (
            select
                x.work_id,
                x.country_id,
                min(x.shown_at) as first_shown
            from transmission as x
            where x.line_id = l.line_id
            group by x.work_id, x.country_id
        ) as f
    union all
    select
        r.line_id,
        r.work_id,
        r.country_id,
        r.run_number + 1 as run_number,
        n.shown_at,
        r.run_days
    from run as r
    cross join lateral (
        select x.shown_at
        from transmission as x
        where
            x.line_id = r.line_id
            and x.work_id = r.work_id
            and x.country_id = r.country_id
            and x.shown_at >= r.started_at + make_interval(days => r.run_days)
        order by x.shown_at
        limit 1
    ) as n
)

select
    line_id,
    work_id,
    country_id,
    run_number,
    started_at,
    started_at + make_interval(days => run_days) as closes_at
from run;

create view run_usage as
select
    l.deal_id,
    r.line_id,
    r.work_id,
    r.country_id,
    l.max_runs,
    count(*)::integer as runs_used,
    greatest(count(*) - l.max_runs, 0)::integer as runs_over,
    max(r.started_at) as last_run_at
from licence_run as r
inner join deal_line as l on r.line_id = l.line_id
group by l.deal_id, r.line_id, r.work_id, r.country_id, l.max_runs;
