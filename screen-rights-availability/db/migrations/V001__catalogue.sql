-- Works, territories and media are trees. A contract may name any node ("Europe", "all television",
-- a whole series), but availability is only ever decided at the leaves: one film or season, in one
-- country, in one medium. The *_leaf tables hold every node's leaves, so expanding a contract is a
-- join.
create extension if not exists btree_gist;

create type work_kind as enum ('film', 'series', 'season');

create table work (
    work_id integer generated always as identity primary key,
    parent_id integer references work (work_id),
    kind work_kind not null,
    title text not null check (length(trim(title)) > 0),
    released integer not null check (released between 1900 and 2100),
    check ((kind = 'season') = (parent_id is not null))
);
create index work_parent_idx on work (parent_id);

create table territory (
    territory_id integer generated always as identity primary key,
    parent_id integer references territory (territory_id),
    code text not null unique check (code ~ '^[A-Z]{2,12}$'),
    territory_name text not null,
    -- Only countries have a time zone, and only countries are leaves.
    time_zone text
);
create index territory_parent_idx on territory (parent_id);

create table media (
    media_id integer generated always as identity primary key,
    parent_id integer references media (media_id),
    code text not null unique check (code ~ '^[A-Z]{3,12}$'),
    media_name text not null
);
create index media_parent_idx on media (parent_id);

create table work_leaf (
    ancestor_id integer not null references work (work_id) on delete cascade,
    work_id integer not null references work (work_id) on delete cascade,
    primary key (ancestor_id, work_id)
);
create table territory_leaf (
    ancestor_id integer not null references territory (territory_id) on delete cascade,
    country_id integer not null references territory (territory_id) on delete cascade,
    primary key (ancestor_id, country_id)
);
create table media_leaf (
    ancestor_id integer not null references media (media_id) on delete cascade,
    media_id integer not null references media (media_id) on delete cascade,
    primary key (ancestor_id, media_id)
);

-- The trees are small and change a few times a year, so a change rebuilds the whole expansion.
create function rebuild_work_leaf() returns trigger
language plpgsql
as $$
begin
    delete from work_leaf;
    insert into work_leaf (ancestor_id, work_id)
    select work_id, work_id from work where kind <> 'series'
    union all
    select parent_id, work_id from work where kind = 'season';
    return null;
end;
$$;
create trigger work_leaf_rebuild
after insert or update of parent_id, kind or delete on work
for each statement execute function rebuild_work_leaf();

create function rebuild_territory_leaf() returns trigger
language plpgsql
as $$
begin
    delete from territory_leaf;
    insert into territory_leaf (ancestor_id, country_id)
    with recursive walk as (
        select territory_id as ancestor_id, territory_id from territory
        union all
        select w.ancestor_id, t.territory_id
        from walk as w
        join territory as t on t.parent_id = w.territory_id
    )
    select w.ancestor_id, w.territory_id
    from walk as w
    join territory as t using (territory_id)
    where t.time_zone is not null;
    return null;
end;
$$;
create trigger territory_leaf_rebuild
after insert or update of parent_id, time_zone or delete on territory
for each statement execute function rebuild_territory_leaf();

create function rebuild_media_leaf() returns trigger
language plpgsql
as $$
begin
    delete from media_leaf;
    insert into media_leaf (ancestor_id, media_id)
    with recursive walk as (
        select media_id as ancestor_id, media_id from media
        union all
        select w.ancestor_id, m.media_id
        from walk as w
        join media as m on m.parent_id = w.media_id
    )
    select w.ancestor_id, w.media_id
    from walk as w
    where not exists (select from media as child where child.parent_id = w.media_id);
    return null;
end;
$$;
create trigger media_leaf_rebuild
after insert or update of parent_id or delete on media
for each statement execute function rebuild_media_leaf();

create function territory_id_of(p_code text) returns integer
language plpgsql
stable
as $$
declare
    v_id integer;
begin
    select territory_id into v_id from territory where code = p_code;
    if v_id is null then
        raise exception 'unknown territory %', p_code using errcode = 'P0002';
    end if;
    return v_id;
end;
$$;

create function media_id_of(p_code text) returns integer
language plpgsql
stable
as $$
declare
    v_id integer;
begin
    select media_id into v_id from media where code = p_code;
    if v_id is null then
        raise exception 'unknown medium %', p_code using errcode = 'P0002';
    end if;
    return v_id;
end;
$$;

-- The countries a contract covers: a territory less any exceptions ("World excluding USA").
create function countries_in(p_territory_id integer, p_excluded integer []) returns setof integer
language sql
stable
as $$
    select country_id from territory_leaf where ancestor_id = p_territory_id
    except
    select country_id from territory_leaf where ancestor_id = any (p_excluded);
$$;
