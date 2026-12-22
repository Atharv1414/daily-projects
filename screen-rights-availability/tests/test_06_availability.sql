-- The questions sales asks.
create temporary table t as select pg_temp.owned_film('Searchable') as film;
select pg_temp.signed(film, 'DK', 'SVOD', '[2027-03-01,2028-03-01)', true) from t;
select pg_temp.signed(film, 'SE', 'SVOD', '[2028-06-01,2029-01-01)') from t;

select pg_temp.assert_eq(
    exists (
        select 1 from find_available('NORDICS', 'SVOD', '[2027-01-01,2027-03-01)')
        where work_id = (select t.film from t)
    ), true, 'free across the region before the first licence'
);
select pg_temp.assert_eq(
    exists (
        select 1 from find_available('NORDICS', 'SVOD', '[2027-01-01,2027-03-02)')
        where work_id = (select t.film from t)
    ), false, 'one blocked country on one day rules the region out'
);
select pg_temp.assert_eq(
    exists (
        select 1 from find_available('NORDICS', 'SVOD', '[2028-06-01,2028-09-01)')
        where work_id = (select t.film from t)
    ), true, 'a shared licence leaves room for another'
);
select pg_temp.assert_eq(
    exists (
        select 1 from find_available('NORDICS', 'SVOD', '[2028-06-01,2028-09-01)', true)
        where work_id = (select t.film from t)
    ), false, 'but not for an exclusive one'
);
select pg_temp.assert_eq(
    exists (
        select 1 from find_available('NORDICS', 'SUBSCRIPTION', '[2027-04-01,2027-05-01)')
        where work_id = (select t.film from t)
    ), false, 'every medium asked for has to be free'
);
select pg_temp.assert_raises(
    $$select find_available('GB', 'SVOD', '[2027-01-01,)')$$, '22023', 'a window needs an end'
);

select pg_temp.assert_eq(
    (
        select a.free::text
        from availability_of((select t.film from t), 'NORDICS', 'SVOD', true, '2027-01-01') as a
        where a.countries = 'FI IS NO'
    ), '{[2027-01-01,2040-01-01)}', 'countries with the same answer share a line'
);
select pg_temp.assert_eq(
    (
        select count(*)
        from availability_of((select t.film from t), 'NORDICS', 'SVOD', true, '2027-01-01')
    ), 3::bigint, 'and the others get their own'
);
select pg_temp.assert_eq(
    next_window((select t.film from t), 'NORDICS', 'SVOD', 60, true, '2027-01-02')::text,
    '[2028-03-01,2028-06-01)', 'the 58 days before March are too short, the next gap fits'
);
select pg_temp.assert_eq(
    next_window((select t.film from t), 'NORDICS', 'SVOD', 365, true, '2027-01-02')::text,
    '[2029-01-01,2040-01-01)', 'a full year has to wait for both licences'
);
select pg_temp.assert_eq(
    next_window((select t.film from t), 'NORDICS', 'SVOD', 9999, true, '2027-01-02'),
    null::daterange, 'and some requests can never be met'
);
select pg_temp.assert_eq(
    next_window(pg_temp.film('Unowned'), 'GB', 'SVOD', 1), null::daterange,
    'nor can one for a film we do not own'
);

select pg_temp.assert_eq(
    (
        select r.countries::text || '/' || r.renewable_countries
        from renewals_due('2028-02-01', 40, 200) as r
        where r.title = 'Searchable'
    ), '1/1', 'a licence about to end can be renewed'
);
select pg_temp.signed(film, 'DK', 'SVOD', '[2028-05-01,2028-06-01)', true) from t;
select pg_temp.assert_eq(
    (
        select r.countries::text || '/' || r.renewable_countries
        from renewals_due('2028-02-01', 40, 200) as r
        where r.title = 'Searchable'
    ), '1/0', 'until someone else has bought the days after it'
);
select pg_temp.assert_eq(
    (
        select bool_and(i.free_days <= i.owned_days and i.idle_pct between 0 and 100)
        from idle_rights('2027-01-01') as i
    ), true, 'idle days never exceed owned days'
);
select pg_temp.assert_eq(
    (
        select sum(i.owned_days) from idle_rights('2027-01-01') as i
        where i.territory_code is not null
    ), (
        select i.owned_days::numeric from idle_rights('2027-01-01') as i
        where i.territory_code is null and i.media_code is null
    ), 'the parts add up to the grand total'
);
