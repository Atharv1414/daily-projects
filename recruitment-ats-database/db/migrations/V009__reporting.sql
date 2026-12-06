-- Reporting: funnel, stage durations, time to hire, recruiter fees, stalled applications,
-- job-search episodes and a materialised pipeline board.

-- Furthest stage each application reached (from history, so rejected-at-interview still
-- counts as reaching interview).
create view application_reach as
select
    a.application_id,
    a.requisition_id,
    r.client_id,
    a.source,
    a.applied_at,
    a.stage as current_stage,
    max(h.stage) filter (where h.stage not in ('rejected', 'withdrawn')) as furthest_stage
from application as a
inner join requisition as r on a.requisition_id = r.requisition_id
inner join application_stage_history as h on a.application_id = h.application_id
group by a.application_id, r.client_id;

-- Conversion funnel by client and source, with subtotals per client, per source and overall.
create view funnel as
select
    c.name as client,
    ar.source::text as source,
    grouping(c.name, ar.source) as grouping_level,
    count(*) as applied,
    count(*) filter (where ar.furthest_stage >= 'screening') as screened,
    count(*) filter (where ar.furthest_stage >= 'shortlisted') as shortlisted,
    count(*) filter (where ar.furthest_stage >= 'interview') as interviewed,
    count(*) filter (where ar.furthest_stage >= 'offer') as offered,
    count(*) filter (where ar.furthest_stage = 'hired') as hired,
    round(
        100.0 * count(*) filter (where ar.furthest_stage = 'hired') / count(*), 2
    ) as applied_to_hire_pct,
    round(
        100.0 * count(*) filter (where ar.furthest_stage = 'hired')
        / nullif(count(*) filter (where ar.furthest_stage >= 'offer'), 0), 1
    ) as offer_acceptance_pct
from application_reach as ar
inner join client as c on ar.client_id = c.client_id
group by grouping sets ((c.name, ar.source), (c.name), (ar.source), ());

-- How long applications sit in each stage, in working days (closed stage periods only).
create view stage_durations as
select
    h.stage,
    count(*) as periods,
    percentile_cont(0.5) within group (
        order by working_days_between(lower(h.during)::date, upper(h.during)::date)
    ) as median_working_days,
    percentile_cont(0.9) within group (
        order by working_days_between(lower(h.during)::date, upper(h.during)::date)
    ) as p90_working_days
from application_stage_history as h
where not upper_inf(h.during) and h.stage not in ('hired', 'rejected', 'withdrawn')
group by h.stage;

-- Time to hire (application to acceptance) and time to fill (requisition opened to first
-- placement), per client, in calendar days.
create view time_to_hire as
select
    c.name as client,
    percentile_cont(0.5) within group (
        order by extract(epoch from p.placed_at - a.applied_at) / 86400
    )::numeric(6, 1) as median_days_to_hire,
    percentile_cont(0.5) within group (
        order by extract(epoch from p.placed_at - r.opened_at) / 86400
    )::numeric(6, 1) as median_days_to_fill,
    count(*) as placements,
    round(avg(p.fee), 2) as avg_fee
from placement as p
inner join application as a on p.application_id = a.application_id
inner join requisition as r on p.requisition_id = r.requisition_id
inner join client as c on p.client_id = c.client_id
group by c.name;

-- Fees by recruiter and month, net of rebates, with a running total for the year and the
-- recruiter's rank in the month.
create view recruiter_fees_monthly as
with monthly as (
    select
        p.credited_to as user_id,
        date_trunc('month', p.placed_at at time zone 'Europe/London')::date as month,
        count(*) as placements,
        sum(p.fee - p.rebate) as net_fees
    from placement as p
    group by p.credited_to, date_trunc('month', p.placed_at at time zone 'Europe/London')
)

select
    u.full_name as recruiter,
    t.name as team,
    m.month,
    m.placements,
    m.net_fees,
    sum(m.net_fees) over (
        partition by m.user_id, date_trunc('year', m.month)
        order by m.month
        rows between unbounded preceding and current row
    ) as ytd_net_fees,
    dense_rank() over (partition by m.month order by m.net_fees desc) as rank_in_month
from monthly as m
inner join app_user as u on m.user_id = u.user_id
left join team as t on u.team_id = t.team_id;

-- Live applications that have not moved for more than 10 working days.
create view stalled_applications as
select
    a.application_id,
    c.full_name as candidate,
    r.title as requisition,
    o.full_name as owner_name,
    a.stage,
    a.stage_entered_at,
    working_days_between(a.stage_entered_at::date, current_date) as working_days_in_stage
from application as a
inner join candidate as c on a.candidate_id = c.candidate_id
inner join requisition as r on a.requisition_id = r.requisition_id
inner join app_user as o on r.owner_id = o.user_id
where
    a.stage not in ('hired', 'rejected', 'withdrawn')
    and a.stage_entered_at < current_date - 14
    and working_days_between(a.stage_entered_at::date, current_date) > 10;

-- Gaps and islands: a candidate's applications form one "job search episode" until there is
-- a gap of more than 90 days between applications. Tells recruiters who is back on the market.
create view candidate_search_episodes as
with ordered as (
    select
        candidate_id,
        applied_at,
        case
            when
                applied_at - lag(applied_at) over w > interval '90 days'
                or lag(applied_at) over w is null then 1
            else 0
        end as starts_episode
    from application
    window w as (partition by candidate_id order by applied_at)
),

numbered as (
    select
        candidate_id,
        applied_at,
        sum(starts_episode) over (partition by candidate_id order by applied_at) as episode
    from ordered
)

select
    candidate_id,
    episode,
    min(applied_at) as started,
    max(applied_at) as last_application,
    count(*) as applications
from numbered
group by candidate_id, episode;

-- Pipeline board for open requisitions. Refreshed concurrently (readers are never blocked),
-- which needs the unique index.
create materialized view requisition_pipeline as
select
    r.requisition_id,
    c.name as client,
    r.title,
    r.openings - r.filled as openings_left,
    (current_date - r.opened_at::date) as days_open,
    count(a.application_id) filter (where a.stage = 'applied') as applied,
    count(a.application_id) filter (where a.stage = 'screening') as screening,
    count(a.application_id) filter (where a.stage = 'shortlisted') as shortlisted,
    count(a.application_id) filter (where a.stage = 'interview') as interview,
    count(a.application_id) filter (where a.stage = 'offer') as offer,
    count(a.application_id) filter (where a.stage = 'hired') as hired
from requisition as r
inner join client as c on r.client_id = c.client_id
left join application as a on r.requisition_id = a.requisition_id
where r.status in ('open', 'on_hold')
group by r.requisition_id, c.name
with no data;

create unique index requisition_pipeline_uidx on requisition_pipeline (requisition_id);

create function refresh_requisition_pipeline() returns void
language plpgsql
as $$
begin
    if (select relispopulated from pg_class where oid = 'requisition_pipeline'::regclass) then
        refresh materialized view concurrently requisition_pipeline;
    else
        refresh materialized view requisition_pipeline;
    end if;
end;
$$;
