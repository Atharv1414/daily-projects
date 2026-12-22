-- The questions the sales team asks all day.

-- "What can I sell for this place, medium and window?" lists works free in every country asked for.
-- Counting countries with a free cell, and comparing with the number wanted, is a relational
-- division.
create function find_available(
    p_territory text, p_media text, p_window daterange, p_exclusive boolean default false
) returns table (work_id integer, title text)
language plpgsql
stable
as $$
declare
    v_countries integer[] := array(select countries_in(territory_id_of(p_territory), '{}'));
    v_media integer[] := array(
        select media_id from media_leaf where ancestor_id = media_id_of(p_media)
    );
begin
    if p_window is null or isempty(p_window) or lower_inf(p_window) or upper_inf(p_window) then
        raise exception 'the window needs a first and last day' using errcode = '22023';
    end if;
    if p_exclusive then
        return query
        select r.work_id, w.title
        from rights_cell as r
        join work as w using (work_id)
        where r.country_id = any (v_countries) and r.media_id = any (v_media)
          and r.exclusive_free @> p_window
        group by r.work_id, w.title
        having count(*) = cardinality(v_countries) * cardinality(v_media)
        order by r.work_id;
    else
        return query
        select r.work_id, w.title
        from rights_cell as r
        join work as w using (work_id)
        where r.country_id = any (v_countries) and r.media_id = any (v_media)
          and r.shared_free @> p_window
        group by r.work_id, w.title
        having count(*) = cardinality(v_countries) * cardinality(v_media)
        order by r.work_id;
    end if;
end;
$$;

-- When one work is free, with countries that share the same windows on one line.
create function availability_of(
    p_work_id integer, p_territory text, p_media text, p_exclusive boolean default false,
    p_from date default current_date
) returns table (media_code text, countries text, free datemultirange)
language sql
stable
as $$
    select
        m.code,
        string_agg(t.code, ' ' order by t.code),
        f.free
    from work_leaf as w
    cross join countries_in(territory_id_of(p_territory), '{}') as c (country_id)
    join media_leaf as ml on ml.ancestor_id = media_id_of(p_media)
    left join rights_cell as r
        on (r.work_id, r.country_id, r.media_id) = (w.work_id, c.country_id, ml.media_id)
    cross join lateral (
        select coalesce(case when p_exclusive then r.exclusive_free else r.shared_free end, '{}')
               * datemultirange(daterange(p_from, null)) as free
    ) as f
    join territory as t on t.territory_id = c.country_id
    join media as m on m.media_id = ml.media_id
    where w.ancestor_id = p_work_id
    group by m.code, f.free
    order by m.code, f.free;
$$;

-- "Not free then? When could they have it?" The first gap of p_days, or longer, that is open in
-- every country and medium asked for.
create function next_window(
    p_work_id integer, p_territory text, p_media text, p_days integer,
    p_exclusive boolean default false, p_from date default current_date
) returns daterange
language sql
stable
as $$
    with cells as (
        select coalesce(case when p_exclusive then r.exclusive_free else r.shared_free end,
                        '{}'::datemultirange) as free
        from work_leaf as w
        cross join countries_in(territory_id_of(p_territory), '{}') as c (country_id)
        join media_leaf as ml on ml.ancestor_id = media_id_of(p_media)
        left join rights_cell as r
            on (r.work_id, r.country_id, r.media_id) = (w.work_id, c.country_id, ml.media_id)
        where w.ancestor_id = p_work_id
    ),
    everywhere as (
        select range_intersect_agg(free) * datemultirange(daterange(p_from, null)) as free
        from cells
    )
    select gap
    from everywhere cross join lateral unnest(free) as gap
    where upper(gap) is null or upper(gap) - lower(gap) >= p_days
    order by gap
    limit 1;
$$;

-- Finding cells free for a whole window is a containment test on a set of ranges: GiST territory.
-- btree_gist lets the country and medium share the index.
create index rights_cell_shared_idx on rights_cell using gist (media_id, country_id, shared_free);
create index rights_cell_exclusive_idx
on rights_cell using gist (media_id, country_id, exclusive_free);
