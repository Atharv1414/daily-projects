-- Expanding contracts into countries and media.
select pg_temp.assert_eq(
    (select count(*) from countries_in(territory_id_of('WORLD'), '{}')), 38::bigint,
    'the world is 38 countries'
);
select pg_temp.assert_eq(
    (
        select string_agg(t.code, ' ' order by t.code)
        from countries_in(territory_id_of('NORDICS'), '{}') as c (id)
        inner join territory as t on c.id = t.territory_id
    ), 'DK FI IS NO SE', 'the Nordics expand through two levels'
);
select pg_temp.assert_eq(
    (
        select count(*)
        from countries_in(territory_id_of('WORLD'), array[territory_id_of('NORTHAMERICA')])
    ), 36::bigint, 'an excluded region takes its countries with it'
);
select pg_temp.assert_eq(
    (select count(*) from countries_in(territory_id_of('GB'), '{}')), 1::bigint,
    'a country is its own leaf'
);
select pg_temp.assert_eq(
    (
        select count(*) from media_leaf
        where ancestor_id = media_id_of('ALLMEDIA')
    ), 8::bigint, 'all media is eight outlets'
);
select pg_temp.assert_raises($$select territory_id_of('ATLANTIS')$$, 'P0002', 'unknown territory');
select pg_temp.assert_raises($$select media_id_of('HOLOGRAM')$$, 'P0002', 'unknown medium');

insert into territory (parent_id, code, territory_name, time_zone)
values (territory_id_of('NORDICS'), 'GL', 'Greenland', 'America/Nuuk');
select pg_temp.assert_eq(
    (select count(*) from countries_in(territory_id_of('EUROPE'), '{}')), 21::bigint,
    'a new country joins every region above it'
);

insert into work (kind, title, released) values ('series', 'Test series', 2021);
insert into work (parent_id, kind, title, released)
select
    w.work_id as parent_id,
    'season' as kind,
    'Test season ' || n as title,
    2021 as released
from work as w cross join generate_series(1, 3) as n
where w.title = 'Test series';
select pg_temp.assert_eq(
    (
        select count(*) from work_leaf as l
        inner join work as w on l.ancestor_id = w.work_id
        where w.title = 'Test series'
    ), 3::bigint, 'a series is sold as its seasons'
);
select pg_temp.assert_raises(
    $$insert into work (kind, title, released) values ('season', 'Orphan', 2021)$$, '23514',
    'a season needs a series'
);
