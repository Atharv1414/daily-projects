-- What broadcasters showed, and how many runs that used.
create temporary table t as select pg_temp.owned_film() as film;
create temporary table d as
select
    pg_temp.signed(
        t.film,
        'GB',
        'FREETV',
        '[2027-01-01,2027-07-01)',
        false,
        '{"max_runs": 2, "run_days": 7}',
        5
    ) as deal
from t;

select pg_temp.assert_eq(
    broadcast_day('2027-07-01 00:30+00', 'Europe/London'), date '2027-06-30',
    'half past one in the morning belongs to the night before'
);
select pg_temp.assert_eq(
    broadcast_day('2027-07-01 05:00+00', 'Europe/London'), date '2027-07-01',
    'six in the morning starts a new day, summer time included'
);
select pg_temp.assert_eq(
    broadcast_day('2027-01-01 02:00+00', 'America/New_York'), date '2026-12-31',
    'the day is the local one'
);

create function pg_temp.report(p_licensee integer, p_ref text, p_at text) returns text
language sql
as $$
    select loaded || ' ' || repeated || ' ' || unlicensed
    from report_transmissions(p_licensee, jsonb_build_array(jsonb_build_object(
        'ref', p_ref, 'work', (select t.film from t), 'country', 'GB', 'media', 'FREETV',
        'shown_at', p_at
    )));
$$;
select pg_temp.assert_eq(pg_temp.report(5, 'a', '2027-02-01 21:00+00'), '1 0 0', 'normal showing');
select pg_temp.assert_eq(pg_temp.report(5, 'a', '2027-02-01 21:00+00'), '0 1 0', 'sent again');
select pg_temp.assert_eq(
    pg_temp.report(5, 'last', '2027-07-01 00:30+00'), '1 0 0',
    'after midnight on the last night is still licensed'
);
select pg_temp.assert_eq(
    pg_temp.report(5, 'late', '2027-07-01 20:00+01'), '1 0 1', 'the next evening is not'
);
select pg_temp.assert_eq(
    pg_temp.report(6, 'b', '2027-02-01 21:00+00'), '1 0 1', 'nor is another channel'
);
select pg_temp.assert_raises($$
    select report_transmissions(5, '[{"ref": "c", "work": 1, "country": "ZZ", "media": "FREETV",
                                      "shown_at": "2027-02-01 21:00+00"}]')
$$, '23502', 'an unknown country is refused, not guessed');

-- Runs: repeats within seven days of the first showing are free. After that a new run begins,
-- even if the last repeat was only yesterday.
select
    pg_temp.report(
        5, 'r' || n, (timestamptz '2027-02-01 21:00+00' + n * interval '3 days')::text
    )
from generate_series(1, 4) as n;
select pg_temp.assert_eq(
    (
        select
            string_agg(
                to_char(r.started_at at time zone 'UTC', 'MM-DD'), ' ' order by r.run_number
            )
        from licence_run as r inner join deal_line as l on r.line_id = l.line_id
        where l.deal_id = (select d.deal from d)
    ), '02-01 02-10 07-01', 'showings on days 0, 3, 6, 9 and 12 make two runs, not one'
);
select pg_temp.assert_eq(
    (
        select u.runs_used || ' used, ' || u.runs_over || ' over' from run_usage as u
        where u.deal_id = (select d.deal from d)
    ), '3 used, 1 over', 'the third run breaks the licence'
);
select pg_temp.assert_eq(
    pg_temp.report(5, 'edge', '2027-02-08 21:00+00'), '1 0 0', 'a showing exactly seven days on'
);
select pg_temp.assert_eq(
    (
        select to_char(r.started_at at time zone 'UTC', 'MM-DD')
        from licence_run as r inner join deal_line as l on r.line_id = l.line_id
        where l.deal_id = (select d.deal from d) and r.run_number = 2
    ), '02-08', 'starts the next run, and moves the one after'
);

-- Paperwork that arrives after the broadcast.
select pg_temp.signed(film, 'GB', 'FREETV', '[2027-07-01,2027-08-01)', false, '{}', 5) from t;
select pg_temp.assert_eq(
    (select rematch_transmissions(film) from t), 1, 'the late showing finds its new licence'
);
select pg_temp.assert_eq(
    (select rematch_transmissions(film) from t), 0, 'and matching again changes nothing'
);

-- A licence for a whole series counts each season's runs apart.
create temporary table s as
with series as (
    insert into work (kind, title, released) values ('series', 'Two seasons', 2020)
    returning work_id
)

select work_id as series from series;
insert into work (parent_id, kind, title, released)
select
    s.series as parent_id,
    'season' as kind,
    'Season ' || n as title,
    2020 as released
from s cross join generate_series(1, 2) as n;
select pg_temp.own(s.series, 'GB', 'FREETV', '[2025-01-01,2030-01-01)') from s;
select
    pg_temp.signed(
        s.series, 'GB', 'FREETV', '[2027-01-01,2028-01-01)', false, '{"max_runs": 1}', 5
    )
from s;
select
    report_transmissions(5, jsonb_agg(jsonb_build_object(
        'ref', w.title, 'work', w.work_id, 'country', 'GB', 'media', 'FREETV',
        'shown_at',
        timestamptz '2027-03-01 21:00+00' + right(w.title, 1)::integer * interval '30 days'
    )))
from work as w
where w.parent_id = (select s.series from s);
select pg_temp.assert_eq(
    (
        select string_agg(u.runs_used || '/' || u.max_runs, ' ') from run_usage as u
        inner join work as w on u.work_id = w.work_id
        where w.parent_id = (select s.series from s)
    ), '1/1 1/1', 'one run of each season is not two runs'
);
