-- The seeded library, built through the real functions by scripts/test.sh.
select pg_temp.assert_healthy('nothing is wrong after hundreds of deals');
select pg_temp.assert_eq((select count(*) > 60 from claim), true, 'there are claims to check');
select pg_temp.assert_eq((select count(*) > 20 from transmission), true, 'and showings');
select pg_temp.assert_eq(
    (
        select count(*) from claim as a
        inner join claim as b
            on
                a.work_id = b.work_id and a.country_id = b.country_id and a.media_id = b.media_id
                and a.period && b.period and a.deal_id < b.deal_id
        where a.kind = 'exclusive' and b.kind in ('exclusive', 'shared')
    ), 0::bigint, 'nothing exclusive is sold twice, checked without the constraint'
);
select pg_temp.assert_eq(
    (
        select count(*) from rights_cell as r
        inner join claim as c
            on r.work_id = c.work_id and r.country_id = c.country_id and r.media_id = c.media_id
        where c.kind <> 'shared' and r.shared_free && c.period
    ), 0::bigint, 'nothing on sale is already taken'
);
select pg_temp.assert_eq(
    (
        select count(*) from deal
        where status = 'draft'
    ), 0::bigint, 'refused deals leave no trace'
);
select pg_temp.assert_eq(refresh_cells(array(select work_id from work)), 0, 'a refresh is a no-op');
