-- Every pair of claims that can and cannot sit together.
create temporary table t as select pg_temp.owned_film() as film;
select pg_temp.signed(film, 'DE', 'SVOD', '[2027-01-01,2028-01-01)') from t;
select pg_temp.assert_eq(
    (select pg_temp.verdict(pg_temp.draft(film, 'DE', 'SVOD', '[2027-01-01,2028-01-01)')) from t),
    'ok', 'two shared licences overlap happily'
);
select pg_temp.assert_eq(
    (
        select pg_temp.verdict(pg_temp.draft(film, 'DE', 'SVOD', '[2027-06-01,2029-01-01)', true))
        from t
    ), 'exclusive wanted, but a shared licence is already sold', 'exclusive after shared is refused'
);
select pg_temp.assert_eq(
    (
        select pg_temp.verdict(pg_temp.draft(film, 'DE', 'SVOD', '[2028-01-01,2029-01-01)', true))
        from t
    ), 'ok', 'a licence may start the day another ends'
);
select pg_temp.assert_eq(
    (
        select pg_temp.verdict(pg_temp.draft(film, 'AT', 'SVOD', '[2027-01-01,2028-01-01)', true))
        from t
    ), 'ok', 'next door is another market'
);
select pg_temp.assert_eq(
    (
        select pg_temp.verdict(pg_temp.draft(film, 'DE', 'PAYTV', '[2027-01-01,2028-01-01)', true))
        from t
    ), 'ok', 'and so is another medium'
);

create temporary table e as
select pg_temp.signed(t.film, 'BENELUX', 'PAYTV', '[2027-01-01,2029-01-01)', true) as deal from t;
select pg_temp.assert_eq(
    (select pg_temp.verdict(pg_temp.draft(film, 'NL', 'PAYTV', '[2028-12-31,2030-01-01)')) from t),
    'sold exclusively to another licensee', 'one shared day is enough to refuse'
);
select pg_temp.assert_eq(
    (
        select pg_temp.verdict(pg_temp.draft(
            film, 'EUROPE', 'SUBSCRIPTION', '[2028-01-01,2028-02-01)', true
        )) from t
    ), 'sold exclusively to another licensee', 'found from a wider territory and medium'
);
create temporary table x as
select pg_temp.draft(t.film, 'EUROPE', 'PAYTV', '[2028-06-01,2030-01-01)', true) as deal from t;
select pg_temp.assert_eq(
    (select c.countries || ' ' || c.days::text from x, explain_conflicts(x.deal) as c),
    'BE LU NL [2028-06-01,2029-01-01)', 'the explanation groups countries and names the days'
);
select pg_temp.assert_eq(
    (select c.other_deal_id from x, explain_conflicts(x.deal) as c), (select e.deal from e),
    'and the deal in the way'
);

-- Rights nobody sold us.
select pg_temp.assert_eq(
    (
        select pg_temp.verdict(pg_temp.draft(film, 'JP', 'DISC', '[2039-06-01,2040-06-01)'))
        from t
    ), 'we do not hold these rights', 'a licence cannot outlast our own rights'
);
select pg_temp.assert_raises(
    $$select sign_deal(pg_temp.draft(pg_temp.film(), 'JP', 'DISC', '[2027-01-01,2028-01-01)'))$$,
    'P0001', 'nor cover a film we never bought'
);
select pg_temp.assert_raises(
    $$select sign_deal(pg_temp.draft(film, 'BE', 'PAYTV', '[2027-01-01,2028-01-01)')) from t$$,
    '23P01', 'a clash raises the exclusion error'
);

-- The constraint itself, with every function bypassed.
select pg_temp.assert_raises($$
    insert into claim (deal_id, line_id, work_id, country_id, media_id, period, kind)
    select d.deal_id, l.line_id, t.film, territory_id_of('BE'), media_id_of('PAYTV'),
           daterange('2028-01-01', '2028-02-01'), 'shared'
    from t, deal as d join deal_line as l using (deal_id)
    where d.deal_id <> (select e.deal from e) limit 1
$$, '23P01', 'even a bare insert cannot double-sell');

-- One deal, several lines.
create temporary table m as select create_deal(2, 'UK', jsonb_build_array(
    pg_temp.line(t.film, 'GB', 'SVOD', '[2027-01-01,2028-01-01)', true),
    pg_temp.line(t.film, 'GB', 'SVOD', '[2027-06-01,2029-01-01)', true)
)) as deal from t;
select pg_temp.assert_eq(
    (select pg_temp.verdict(deal) from m), 'ok', 'a deal does not clash with itself'
);
select pg_temp.assert_healthy('the grid survived all of that');
