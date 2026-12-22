-- Offers, holds, signatures, early endings.
create temporary table t as
select
    pg_temp.owned_film() as film,
    timestamptz '2026-12-01 12:00+00' as noon;
create temporary table d as
select pg_temp.draft(t.film, 'ES', 'SVOD', '[2027-01-01,2028-01-01)', true) as deal from t;
select offer_deal(d.deal, 14, t.noon) from d, t;
select pg_temp.assert_eq(
    (
        select status::text || ' ' || hold_until from deal
        where deal_id = (select d.deal from d)
    ),
    'offered ' || (timestamptz '2026-12-15 12:00+00')::text, 'an offer holds the rights for a while'
);
create temporary table rival as
select pg_temp.draft(t.film, 'IBERIA', 'SVOD', '[2027-06-01,2027-09-01)') as deal from t;
select pg_temp.assert_raises(
    $$select sign_deal(rival.deal, t.noon + interval '13 days') from rival, t$$, '23P01',
    'nobody else can sign while the hold runs'
);
select pg_temp.assert_eq(
    (select expire_holds(noon + interval '13 days') from t), 0, 'a live hold is not swept'
);
select pg_temp.assert_raises(
    $$select sign_deal(d.deal, t.noon + interval '14 days') from d, t$$, '55000',
    'a lapsed hold cannot be signed'
);
select sign_deal(rival.deal, t.noon + interval '14 days') from rival, t;
select pg_temp.assert_eq(
    (
        select status::text from deal
        where deal_id = (select d.deal from d)
    ), 'expired',
    'a rival can sign over a lapsed hold before the sweeper gets there'
);
select pg_temp.assert_eq(
    (
        select string_agg(e.to_status::text, ' ' order by e.event_id) from deal_event as e
        where e.deal_id = (select d.deal from d)
    ), 'draft offered expired', 'the history is kept'
);
select pg_temp.assert_eq(
    (
        select e.note from deal_event as e
        where e.deal_id = (select d.deal from d) and e.to_status = 'expired'
    ), 'hold lapsed', 'with the reason'
);
select pg_temp.assert_raises('delete from deal_event', '55000', 'and cannot be deleted');
select pg_temp.assert_raises('update deal_event set note = null', '55000', 'or edited');

create temporary table w as
select pg_temp.draft(t.film, 'US', 'AVOD', '[2027-01-01,2028-01-01)', true) as deal from t;
select offer_deal(w.deal, 5, t.noon) from w, t;
select pg_temp.assert_eq((select expire_holds('2026-12-06 12:00+00')), 1, 'the sweeper works');
select pg_temp.assert_eq((select expire_holds('2026-12-06 12:00+00')), 0, 'and has nothing left');
select pg_temp.assert_eq(
    (select pg_temp.free(film, 'US', 'AVOD', true) from t), '{[2020-01-01,2040-01-01)}',
    'the rights are back on sale'
);

create temporary table o as
select pg_temp.draft(t.film, 'CA', 'AVOD', '[2027-01-01,2028-01-01)', true) as deal from t;
select offer_deal(o.deal, 30) from o;
select withdraw_deal(o.deal, 'buyer went quiet') from o;
select pg_temp.assert_eq(
    (
        select count(*) from claim
        where deal_id = (select o.deal from o)
    ), 0::bigint,
    'withdrawing lets go of the rights'
);
select pg_temp.assert_raises(
    'select sign_deal(o.deal) from o', '55000', 'a withdrawn deal stays withdrawn'
);
select pg_temp.assert_raises('select sign_deal(-1)', 'P0002', 'unknown deals are reported');
select pg_temp.assert_raises(
    $$select offer_deal(pg_temp.draft(film, 'GB', 'DISC', '[2027-01-01,2028-01-01)'), 365) from t$$,
    '22023', 'holds are capped at 90 days'
);

-- Ending early.
create temporary table s as
select
    pg_temp.signed(
        t.film,
        'IT',
        'PAYTV',
        '[2027-01-01,2030-01-01)',
        true,
        '{"holdbacks": [{"media": "FREETV"}]}'
    ) as deal
from t;
select terminate_deal(s.deal, '2028-01-01', 'channel closed') from s;
select pg_temp.assert_eq(
    (select pg_temp.free(film, 'IT', 'PAYTV') from t),
    '{[2020-01-01,2027-01-01),[2028-01-01,2040-01-01)}', 'the unused years are free again'
);
select pg_temp.assert_eq(
    (select pg_temp.free(film, 'IT', 'FREETV') from t),
    '{[2020-01-01,2027-01-01),[2028-01-01,2040-01-01)}', 'and the holdback ends with them'
);
select pg_temp.assert_raises(
    $$select terminate_deal(rival.deal, '2027-07-01', '  ') from rival$$, '22023',
    'a termination needs a reason'
);

-- Changing dates.
create temporary table x as
select pg_temp.signed(t.film, 'PL', 'SVOD', '[2027-01-01,2028-01-01)', true) as deal from t;
select pg_temp.signed(film, 'PL', 'SVOD', '[2029-01-01,2030-01-01)') from t;
select change_line_end(l.line_id, '2029-01-01')
from deal_line as l
inner join x on l.deal_id = x.deal;
select pg_temp.assert_eq(
    (select pg_temp.free(film, 'PL', 'SVOD') from t),
    '{[2020-01-01,2027-01-01),[2029-01-01,2040-01-01)}', 'extending up to the next licence works'
);
select pg_temp.assert_raises(
    $$select change_line_end(l.line_id, '2029-01-02')
      from deal_line as l join x on l.deal_id = x.deal$$,
    '23P01', 'one day further does not'
);
select pg_temp.assert_eq(
    (select upper(l.period) from deal_line as l inner join x on l.deal_id = x.deal),
    date '2029-01-01', 'and the refused change left nothing behind'
);

-- Bad input.
select pg_temp.assert_raises($$select create_deal(1, 'UK', '[]')$$, '22023', 'no lines');
select pg_temp.assert_raises($$select create_deal(1, 'MARS', '[{}]')$$, '23514', 'no such team');
select pg_temp.assert_raises(
    $$select pg_temp.draft(film, 'GB', 'SVOD', '[2028-01-01,)') from t$$, '23514',
    'a licence must end'
);
select pg_temp.assert_healthy('the grid is still right');
