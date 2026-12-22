-- A deal that is on offer or signed is expanded into claims, one for each cell it touches. The
-- database itself refuses two claims that can't both be honoured.
create type claim_kind as enum ('exclusive', 'shared', 'holdback');

create table claim (
    claim_id bigint generated always as identity primary key,
    deal_id integer not null references deal (deal_id) on delete cascade,
    line_id integer not null references deal_line (line_id) on delete cascade,
    work_id integer not null references work (work_id),
    country_id integer not null references territory (territory_id),
    media_id integer not null references media (media_id),
    period daterange not null check (not isempty(period)),
    kind claim_kind not null,
    -- Claims clash when they overlap and their groups differ. Shared licences are in group 0 and
    -- holdbacks all in group -1, so each kind sits happily beside its own; an exclusive licence is
    -- alone in its deal's group and clashes with every other.
    clash_group integer not null generated always as (
        case kind when 'shared' then 0 when 'holdback' then -1 else deal_id end
    ) stored,
    constraint claims_do_not_clash exclude using gist (
        work_id with =,
        country_id with =,
        media_id with =,
        period with &&,
        clash_group with <>
    )
);
create index claim_line_idx on claim (line_id);
create index claim_deal_idx on claim (deal_id);

-- The claims a deal needs. A holdback binds everyone but the deal that asked for it, so days the
-- same deal has licensed are cut out of it.
create function proposed_claims(p_deal_id integer) returns table (
    line_id integer, work_id integer, country_id integer, media_id integer,
    period daterange, kind claim_kind
)
language sql
stable
as $$
    with licensed as (
        select
            l.line_id,
            w.work_id,
            c.country_id,
            m.media_id,
            l.period,
            case when l.is_exclusive then 'exclusive' else 'shared' end::claim_kind as kind
        from deal_line as l
        join work_leaf as w on w.ancestor_id = l.work_id
        join media_leaf as m on m.ancestor_id = l.media_id
        cross join lateral countries_in(l.territory_id, l.excluded_territories) as c (country_id)
        where l.deal_id = p_deal_id
    ),
    own as (
        select work_id, country_id, media_id, range_agg(period) as periods
        from licensed
        group by work_id, country_id, media_id
    ),
    promised as (
        select
            l.line_id,
            w.work_id,
            c.country_id,
            m.media_id,
            daterange(
                lower(l.period) - h.days_before_start,
                coalesce(lower(l.period) + h.days_after_start, upper(l.period))
            ) as period
        from deal_line as l
        join holdback as h using (line_id)
        join work_leaf as w on w.ancestor_id = l.work_id
        join media_leaf as m on m.ancestor_id = h.media_id
        cross join lateral countries_in(l.territory_id, l.excluded_territories) as c (country_id)
        where l.deal_id = p_deal_id
    )
    select * from licensed
    union all
    select p.line_id, p.work_id, p.country_id, p.media_id, part, 'holdback'::claim_kind
    from promised as p
    left join own as o using (work_id, country_id, media_id)
    cross join lateral unnest(
        datemultirange(p.period) - coalesce(o.periods, '{}'::datemultirange)
    ) as part;
$$;

-- Recomputes the grid for some works from acquisitions and claims, writing only cells that changed.
-- Working from the source each time, instead of adding and subtracting, means it can't drift.
create function computed_cells(p_work_ids integer []) returns table (
    work_id integer, country_id integer, media_id integer,
    owned datemultirange, shared_free datemultirange, exclusive_free datemultirange
)
language sql
stable
as $$
    with bought as (
        select w.work_id, c.country_id, m.media_id, range_agg(a.period) as owned
        from work_leaf as w
        join acquisition as a on a.work_id = w.ancestor_id
        join media_leaf as m on m.ancestor_id = a.media_id
        cross join lateral countries_in(a.territory_id, a.excluded_territories) as c (country_id)
        where w.work_id = any (p_work_ids)
        group by w.work_id, c.country_id, m.media_id
    ),
    taken as (
        select
            c.work_id, c.country_id, c.media_id,
            range_agg(c.period) as by_anyone,
            range_agg(c.period) filter (where c.kind <> 'shared') as by_exclusive
        from claim as c
        where c.work_id = any (p_work_ids)
        group by c.work_id, c.country_id, c.media_id
    )
    select
        b.work_id, b.country_id, b.media_id, b.owned,
        b.owned - coalesce(t.by_exclusive, '{}'),
        b.owned - coalesce(t.by_anyone, '{}')
    from bought as b
    left join taken as t using (work_id, country_id, media_id);
$$;

create function refresh_cells(p_work_ids integer []) returns integer
language plpgsql
security definer
set search_path = public, pg_temp
as $$
declare
    v_changed integer;
begin
    if coalesce(cardinality(p_work_ids), 0) = 0 then
        return 0;
    end if;
    perform lock_works(p_work_ids);
    with fresh as materialized (
        select * from computed_cells(p_work_ids)
    ),
    written as (
        insert into rights_cell as r
        select * from fresh
        on conflict (work_id, country_id, media_id) do update
        set owned = excluded.owned,
            shared_free = excluded.shared_free,
            exclusive_free = excluded.exclusive_free
        where (r.owned, r.shared_free, r.exclusive_free)
              is distinct from (excluded.owned, excluded.shared_free, excluded.exclusive_free)
        returning 1
    ),
    dropped as (
        delete from rights_cell as r
        where r.work_id = any (p_work_ids)
          and not exists (
              select from fresh as f
              where (f.work_id, f.country_id, f.media_id) = (r.work_id, r.country_id, r.media_id)
          )
        returning 1
    )
    select (select count(*) from written) + (select count(*) from dropped) into v_changed;
    return v_changed;
end;
$$;

-- Statement-level triggers with transition tables: a 38-country deal refreshes its film once.
create function refresh_from_new() returns trigger
language plpgsql
as $$
begin
    perform refresh_cells(array(
        select distinct l.work_id from new_rows as n join work_leaf as l on l.ancestor_id = n.work_id
    ));
    return null;
end;
$$;
create function refresh_from_old() returns trigger
language plpgsql
as $$
begin
    perform refresh_cells(array(
        select distinct l.work_id from old_rows as o join work_leaf as l on l.ancestor_id = o.work_id
    ));
    return null;
end;
$$;
create function refresh_from_both() returns trigger
language plpgsql
as $$
begin
    perform refresh_cells(array(
        select distinct l.work_id
        from (select work_id from new_rows union select work_id from old_rows) as c
        join work_leaf as l on l.ancestor_id = c.work_id
    ));
    return null;
end;
$$;

create trigger claim_added after insert on claim
referencing new table as new_rows
for each statement execute function refresh_from_new();
create trigger claim_removed after delete on claim
referencing old table as old_rows
for each statement execute function refresh_from_old();
create trigger claim_changed after update on claim
referencing old table as old_rows new table as new_rows
for each statement execute function refresh_from_both();
create trigger acquisition_added after insert on acquisition
referencing new table as new_rows
for each statement execute function refresh_from_new();
create trigger acquisition_removed after delete on acquisition
referencing old table as old_rows
for each statement execute function refresh_from_old();
create trigger acquisition_changed after update on acquisition
referencing old table as old_rows new table as new_rows
for each statement execute function refresh_from_both();
