-- Shorthand for the tests. Everything happens in the test's own rolled-back transaction, on works
-- of its own, so the seeded library underneath doesn't matter.
create function pg_temp.film(p_title text default 'Test film') returns integer
language sql
as $$
    insert into work (kind, title, released) values ('film', p_title, 2020) returning work_id;
$$;

create function pg_temp.own(
    p_work integer,
    p_territory text,
    p_media text,
    p_period daterange,
    p_except text [] default '{}',
    p_advance bigint default 0, p_commission numeric default 25
) returns integer
language sql
as $$
    insert into acquisition (
        licensor_id, work_id, territory_id, excluded_territories, media_id, period,
        advance_pence, commission_pct
    )
    values (
        1, p_work, territory_id_of(p_territory),
        array(select territory_id_of(x) from unnest(p_except) as x), media_id_of(p_media),
        p_period, p_advance, p_commission
    )
    returning acquisition_id;
$$;

-- A film owned worldwide, in all media, for 2020 to 2039.
create function pg_temp.owned_film(p_title text default 'Test film') returns integer
language plpgsql
as $$
declare
    v_work integer := pg_temp.film(p_title);
begin
    perform pg_temp.own(v_work, 'WORLD', 'ALLMEDIA', '[2020-01-01,2040-01-01)');
    return v_work;
end;
$$;

create function pg_temp.line(
    p_work integer, p_territory text, p_media text, p_period daterange,
    p_exclusive boolean default false, p_more jsonb default '{}'
) returns jsonb
language sql
as $$
    select jsonb_build_object(
        'work', p_work, 'territory', p_territory, 'media', p_media, 'from', lower(p_period),
        'to', upper(p_period), 'exclusive', p_exclusive
    ) || p_more;
$$;

create function pg_temp.draft(
    p_work integer, p_territory text, p_media text, p_period daterange,
    p_exclusive boolean default false, p_more jsonb default '{}', p_licensee integer default 1
) returns integer
language sql
as $$
    select create_deal(p_licensee, 'EUROPE', jsonb_build_array(
        pg_temp.line(p_work, p_territory, p_media, p_period, p_exclusive, p_more)
    ));
$$;

create function pg_temp.signed(
    p_work integer, p_territory text, p_media text, p_period daterange,
    p_exclusive boolean default false, p_more jsonb default '{}', p_licensee integer default 1
) returns integer
language plpgsql
as $$
declare
    v_deal integer := pg_temp.draft(
        p_work, p_territory, p_media, p_period, p_exclusive, p_more, p_licensee
    );
begin
    perform sign_deal(v_deal);
    return v_deal;
end;
$$;

-- 'ok', or the reason the deal can't be signed. The attempt is undone either way.
create function pg_temp.verdict(p_deal integer) returns text
language plpgsql
as $$
declare
    v_reason text := coalesce((select reason from explain_conflicts(p_deal) limit 1), 'ok');
    v_signed text;
begin
    begin
        perform sign_deal(p_deal);
        raise exception 'undo' using errcode = 'UNDO1';
    exception
        when sqlstate 'UNDO1' then v_signed := 'ok';
        when others then v_signed := sqlerrm;
    end;
    -- The explanation and the attempt must agree.
    if (v_reason = 'ok') <> (v_signed = 'ok') then
        raise exception 'explained as %, but signing gave %', v_reason, v_signed;
    end if;
    return v_reason;
end;
$$;

create function pg_temp.free(
    p_work integer, p_country text, p_media text, p_exclusive boolean default false
) returns text
language sql
as $$
    select case when p_exclusive then exclusive_free else shared_free end::text
    from rights_cell
    where (work_id, country_id, media_id)
          = (p_work, territory_id_of(p_country), media_id_of(p_media));
$$;

create function pg_temp.assert_healthy(p_label text) returns void
language plpgsql
as $$
begin
    perform pg_temp.assert_eq((select count(*) from integrity_error), 0::bigint, p_label);
end;
$$;
