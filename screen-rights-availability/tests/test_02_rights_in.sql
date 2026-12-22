-- Buying rights, and the grid that follows.
create temporary table t as select pg_temp.film() as film;
select pg_temp.own(film, 'EUROPE', 'FREE', '[2025-01-01,2030-01-01)', '{FR}') from t;
select pg_temp.assert_eq(
    (
        select count(*) from rights_cell
        where work_id = (select t.film from t)
    ), 38::bigint,
    'nineteen countries in two media'
);
select pg_temp.assert_eq(
    (select pg_temp.free(film, 'FR', 'AVOD') from t), null::text, 'nothing in the country left out'
);
select pg_temp.assert_eq(
    (select pg_temp.free(film, 'DE', 'AVOD') from t), '{[2025-01-01,2030-01-01)}',
    'all of the period is free'
);

-- A renewal after a gap, then one that touches.
select pg_temp.own(film, 'DE', 'AVOD', '[2031-01-01,2033-01-01)') from t;
select pg_temp.assert_eq(
    (select pg_temp.free(film, 'DE', 'AVOD') from t),
    '{[2025-01-01,2030-01-01),[2031-01-01,2033-01-01)}', 'a lapse stays a hole'
);
select pg_temp.own(film, 'DE', 'AVOD', '[2030-01-01,2031-01-01)') from t;
select pg_temp.assert_eq(
    (select pg_temp.free(film, 'DE', 'AVOD') from t), '{[2025-01-01,2033-01-01)}',
    'filling the hole joins the ranges'
);
delete from acquisition
where work_id = (select t.film from t) and media_id = media_id_of('FREE');
select pg_temp.assert_eq(
    (
        select count(*) from rights_cell
        where work_id = (select t.film from t)
    ), 1::bigint,
    'cells go when the rights behind them go'
);
select pg_temp.assert_healthy('the grid agrees with its sources');
select pg_temp.assert_raises(
    $$select pg_temp.own((select t.film from t), 'GB', 'AVOD', 'empty')$$, '23514',
    'an empty period is refused'
);
select pg_temp.assert_raises(
    $$select pg_temp.own((select t.film from t), 'GB', 'AVOD', '(,2030-01-01)')$$, '23514',
    'so is one with no beginning'
);

-- Losing rights that have been sold on.
create temporary table a as select pg_temp.film('Shaky') as film;
alter table a add column acquisition_id integer;
update a set acquisition_id = pg_temp.own(film, 'WORLD', 'ALLMEDIA', '[2025-01-01,2035-01-01)');
select pg_temp.signed(film, 'DACH', 'SVOD', '[2027-01-01,2030-01-01)') from a;
select pg_temp.assert_eq(
    (select count(*) from a, stranded_by(a.acquisition_id, '2029-01-01')), 3::bigint,
    'three countries would lose their last year'
);
select pg_temp.assert_raises(
    $$select end_acquisition(acquisition_id, '2029-01-01') from a$$, 'P0001',
    'rights under a licence cannot be given up quietly'
);
select pg_temp.assert_eq(
    (select end_acquisition(acquisition_id, '2030-01-01') from a), 0,
    'giving up unsold years is fine'
);
select pg_temp.assert_eq(
    (select end_acquisition(acquisition_id, '2029-01-01', true) from a), 1,
    'force goes ahead and says how many licences are hit'
);
select pg_temp.assert_eq(
    (
        select count(*) from integrity_error
        where problem = 'licence without rights behind it'
    ), 3::bigint, 'and the nightly check keeps reporting them'
);
