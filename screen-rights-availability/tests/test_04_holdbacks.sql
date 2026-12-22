-- "While we have it on pay TV, keep it off free TV."
create temporary table t as select pg_temp.owned_film() as film;
create temporary table d as
select
    pg_temp.signed(
        t.film, 'UKIRELAND', 'PAYTV', '[2027-01-01,2029-01-01)', true,
        '{"holdbacks": [{"media": "FREE", "days_before": 31, "days_after": 365}]}'
    ) as deal
from t;
select pg_temp.assert_eq(
    (
        select string_agg(distinct m.code || ' ' || c.period::text, ', ')
        from claim as c inner join media as m on c.media_id = m.media_id
        where c.deal_id = (select d.deal from d) and c.kind = 'holdback'
    ), 'AVOD [2026-12-01,2028-01-01), FREETV [2026-12-01,2028-01-01)',
    'the window runs from 31 days before to 365 days after the start'
);
select pg_temp.assert_eq(
    (select pg_temp.free(film, 'IE', 'AVOD') from t),
    '{[2020-01-01,2026-12-01),[2028-01-01,2040-01-01)}', 'held-back days are off sale'
);
select pg_temp.assert_eq(
    (
        select pg_temp.verdict(pg_temp.draft(film, 'GB', 'FREETV', '[2027-12-31,2028-06-01)'))
        from t
    ), 'held back for another licensee', 'a free TV sale inside the window is refused'
);
select pg_temp.assert_eq(
    (
        select pg_temp.verdict(pg_temp.draft(film, 'GB', 'FREETV', '[2028-01-01,2028-06-01)'))
        from t
    ), 'ok', 'and allowed the day it ends'
);
select pg_temp.assert_eq(
    (
        select pg_temp.verdict(pg_temp.draft(
            film,
            'GB',
            'SVOD',
            '[2027-01-01,2028-01-01)',
            true,
            '{"holdbacks": [{"media": "FREE"}]}'
        )) from t
    ), 'ok', 'two buyers can ask for the same silence'
);
select pg_temp.assert_eq(
    (
        select pg_temp.verdict(pg_temp.draft(
            film, 'GB', 'SVOD', '[2027-01-01,2028-01-01)', false,
            '{"holdbacks": [{"media": "PAYTV"}]}'
        )) from t
    ), 'our holdback would break a licence already sold', 'but not one that a sale already breaks'
);

-- The buyer who asked for the holdback is not bound by it.
create temporary table own as select create_deal(3, 'EUROPE', jsonb_build_array(
    pg_temp.line(
        t.film,
        'FR',
        'PAYTV',
        '[2027-01-01,2029-01-01)',
        true,
        '{"holdbacks": [{"media": "FREETV"}]}'
    ),
    pg_temp.line(t.film, 'FR', 'FREETV', '[2028-01-01,2028-07-01)', true)
)) as deal from t;
select sign_deal(deal) from own;
select pg_temp.assert_eq(
    (
        select string_agg(c.kind || ' ' || c.period::text, ', ' order by c.period)
        from claim as c
        where c.deal_id = (select own.deal from own) and c.media_id = media_id_of('FREETV')
    ),
    'holdback [2027-01-01,2028-01-01), exclusive [2028-01-01,2028-07-01), '
    || 'holdback [2028-07-01,2029-01-01)',
    'its own free TV window is cut out of the holdback'
);

-- A holdback on rights we don't hold yet binds us if we buy them later.
create temporary table later as select pg_temp.film('Later') as film;
select pg_temp.own(film, 'GB', 'SVOD', '[2025-01-01,2035-01-01)') from later;
select
    pg_temp.signed(
        film, 'GB', 'SVOD', '[2027-01-01,2028-01-01)', true, '{"holdbacks": [{"media": "AVOD"}]}'
    )
from later;
select pg_temp.own(film, 'GB', 'AVOD', '[2026-01-01,2030-01-01)') from later;
select pg_temp.assert_eq(
    (select pg_temp.free(film, 'GB', 'AVOD') from later),
    '{[2026-01-01,2027-01-01),[2028-01-01,2030-01-01)}', 'the promise covers rights bought later'
);
select pg_temp.assert_healthy('holdbacks leave the grid right');
