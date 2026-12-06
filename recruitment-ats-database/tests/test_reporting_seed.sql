-- Reports and invariants over the seeded data set (about 1,100 applications).

select pg_temp.assert_eq(
    (
        select applied from funnel
        where grouping_level = 3
    ),
    (select count(*) from application),
    'the funnel grand total equals the number of applications'
);

select pg_temp.assert_eq(
    (
        select sum(applied) from funnel
        where grouping_level = 0
    ),
    (
        select applied from funnel
        where grouping_level = 3
    )::numeric,
    'client x source rows add up to the grand total'
);

select pg_temp.assert_eq(
    (
        select
            bool_and(
                applied >= screened and screened >= shortlisted and shortlisted >= interviewed
                and interviewed >= offered and offered >= hired
            )
        from funnel
    ),
    true,
    'every funnel row narrows stage by stage'
);

select pg_temp.assert_eq(
    (
        select hired from funnel
        where grouping_level = 3
    ),
    (select count(*) from placement),
    'hires in the funnel reconcile to placements'
);

select pg_temp.assert_eq(
    (
        select count(*)::integer from application as a
        where (
            select count(*) from application_stage_history as h
            where h.application_id = a.application_id and upper_inf(h.during)
        ) <> 1
    ),
    0,
    'every seeded application has exactly one open history row'
);

select pg_temp.assert_eq(
    (
        select count(*)::integer
        from application as a
        inner join application_stage_history as h
            on a.application_id = h.application_id and upper_inf(h.during)
        where h.stage <> a.stage or lower(h.during) <> a.stage_entered_at
    ),
    0,
    'the open history row always matches the application''s current stage'
);

select pg_temp.assert_eq(
    (
        select count(*)::integer from (
            select
                upper(during) as ended,
                lead(lower(during))
                    over (partition by application_id order by lower(during))
                    as next_started
            from application_stage_history
        ) as h
        where next_started is not null and next_started <> ended
    ),
    0,
    'no gaps between consecutive stage periods anywhere'
);

select pg_temp.assert_eq(
    (
        select count(*)::integer from requisition
        where filled > openings or (status = 'filled') <> (filled = openings)
    ),
    0,
    'requisitions are filled exactly when every opening has a placement'
);

select pg_temp.assert_eq(
    (
        select count(*)::integer from requisition as r
        where r.filled <> (
            select count(*) from placement as p
            where p.requisition_id = r.requisition_id
        )
    ),
    0,
    'the filled counter reconciles to placements'
);

select pg_temp.assert_eq(
    (
        select bool_and(median_working_days <= p90_working_days)
        from stage_durations
    ),
    true,
    'stage durations: the median never exceeds the 90th percentile'
);

select pg_temp.assert_eq(
    (
        select bool_and(ytd_net_fees = expected)
        from (
            select
                f.ytd_net_fees,
                sum(f.net_fees) over (
                    partition by f.recruiter, date_trunc('year', f.month) order by f.month
                ) as expected
            from recruiter_fees_monthly as f
        ) as x
    ),
    true,
    'year-to-date fees are a running total of monthly net fees'
);

select pg_temp.assert_eq(
    (
        select below_four_fifths and adverse_impact_flag from eo_shortlisting
        where client = 'Thistlegate Software' and gender = 'woman'
    ),
    true,
    'the planted shortlisting bias at Thistlegate fails the four-fifths rule and is significant'
);

select pg_temp.assert_eq(
    (
        select count(*)::integer from eo_shortlisting
        where adverse_impact_flag and not (client = 'Thistlegate Software' and gender = 'woman')
    ),
    0,
    'no other group is flagged: elsewhere the data has no planted bias'
);

-- Recompute one z statistic independently from the base tables.
select pg_temp.assert_eq(
    (
        with x as (
            select
                coalesce(eo.gender = 'woman', false) as is_woman,
                exists(
                    select 1 from application_stage_history as h
                    where h.application_id = a.application_id and h.stage = 'shortlisted'
                ) as shortlisted
            from application as a
            inner join requisition as r on a.requisition_id = r.requisition_id
            inner join client as c on r.client_id = c.client_id
            left join candidate_eo as eo on a.candidate_id = eo.candidate_id
            where c.name = 'Thistlegate Software'
        ),

        g as (
            select
                avg(shortlisted::integer) filter (where is_woman) as p1,
                avg(shortlisted::integer) filter (where not is_woman) as p2,
                count(*) filter (where is_woman) as n1,
                count(*) filter (where not is_woman) as n2,
                avg(shortlisted::integer) as p
            from x
        )

        select round((p1 - p2) / sqrt(p * (1 - p) * (1.0 / n1 + 1.0 / n2)), 2) from g
    ),
    (
        select z_vs_rest from eo_shortlisting
        where client = 'Thistlegate Software' and gender = 'woman'
    ),
    'the view''s z statistic reconciles to an independent calculation'
);
select pg_temp.assert_eq(
    (
        select count(*)::integer from eo_shortlisting
        where suppressed and (applicants is not null or shortlist_rate_pct is not null)
    ),
    0,
    'groups under five applicants show no numbers'
);

select refresh_requisition_pipeline();
select pg_temp.assert_eq(
    (
        select coalesce(sum(applied + screening + shortlisted + interview + offer + hired), 0)
        from requisition_pipeline
    ),
    (
        select count(*) from application as a
        inner join requisition as r on a.requisition_id = r.requisition_id
        where r.status in ('open', 'on_hold') and a.stage not in ('rejected', 'withdrawn')
    )::numeric,
    'the materialised pipeline board matches live counts after a concurrent refresh'
);

select pg_temp.assert_eq(
    (select sum(applications) from candidate_search_episodes),
    (select count(*) from application)::numeric,
    'job-search episodes partition every application exactly once'
);

select pg_temp.assert_eq(
    (
        select count(*)::integer from candidate_search_episodes as e1
        inner join candidate_search_episodes as e2
            on e1.candidate_id = e2.candidate_id and e2.episode = e1.episode + 1
        where e2.started - e1.last_application <= interval '90 days'
    ),
    0,
    'consecutive episodes are separated by more than 90 days'
);

select pg_temp.assert_eq(
    (select count(*) > 0 from find_duplicate_candidates()),
    true,
    'the seeded re-registrations are found as duplicates'
);
