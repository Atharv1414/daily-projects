-- Lanternfield Pictures, an invented UK distributor. Every draw comes from a hash of a label, so
-- the same call always builds the same library. Deals go through the real functions, one after
-- another, and many are refused, as they would be in life.
create function seed_draw(p_label text) returns double precision
language sql
immutable
as $$
    select (hashtextextended(p_label, 2026) & 9007199254740991)::double precision / 9007199254740992;
$$;

create function seed_pick(p_label text, p_from text []) returns text
language sql
immutable
as $$
    select p_from[1 + floor(seed_draw(p_label) * cardinality(p_from))::integer];
$$;

create function seed_library(p_works integer) returns void
language plpgsql
as $$
begin
    insert into licensor (licensor_name)
    select x || ' Films' from unnest(array[
        'Ashdown', 'Brightwater', 'Carrow', 'Dovetail', 'Eastlight', 'Foxglove',
        'Greywether', 'Harbourside', 'Ironbridge', 'Juniper Row'
    ]) as x;
    insert into licensee (licensee_name)
    select a || ' ' || b
    from unnest(array['Aurora', 'Beacon', 'Corvid', 'Delta', 'Echo', 'Fjord', 'Gala', 'Halo'])
        with ordinality as x (a, i),
        unnest(array['Television', 'Stream', 'Cinemas', 'Media', 'Plus'])
        with ordinality as y (b, j)
    order by i, j;

    -- Seven films to every three series. A series has one to four seasons.
    insert into work (kind, title, released)
    select
        case when seed_draw('kind' || i) < 0.7 then 'film' else 'series' end::work_kind,
        'The ' || seed_pick('a' || i, '{Salt,Quiet,Last,Paper,Winter,Glass,Hollow,Crooked,Amber,Long}')
        || ' ' || seed_pick('b' || i,
            '{Harbour,Orchard,Witness,Lantern,Crossing,Ministry,Choir,Garden,Verdict,Tide}')
        || ' ' || i,
        1985 + floor(seed_draw('year' || i) * 41)::integer
    from generate_series(1, p_works) as i;
    insert into work (parent_id, kind, title, released)
    select w.work_id, 'season', w.title || ', season ' || n, least(w.released + n - 1, 2027)
    from work as w
    cross join lateral generate_series(
        1, 1 + floor(seed_draw('seasons' || w.work_id) * 4)::integer
    ) as n
    where w.kind = 'series'
    order by w.work_id, n;

    -- Most rights are worldwide, some leave out North America, some cover Europe or the UK only.
    -- One in five lapses and is bought again later, which leaves a hole.
    insert into acquisition (
        licensor_id, work_id, territory_id, excluded_territories, media_id, period,
        advance_pence, commission_pct
    )
    select
        1 + floor(seed_draw('licensor' || w.work_id) * 10)::integer,
        w.work_id,
        territory_id_of(t.code),
        case when d.reach >= 0.5 and d.reach < 0.7
             then array[territory_id_of('NORTHAMERICA')] else '{}' end,
        media_id_of('ALLMEDIA'),
        p.period,
        (1 + floor(seed_draw('advance' || w.work_id) * 40))::bigint * 250000,
        20 + 5 * floor(seed_draw('commission' || w.work_id) * 4)
    from work as w
    cross join lateral (
        select seed_draw('reach' || w.work_id) as reach,
               date '2020-01-01' + floor(seed_draw('start' || w.work_id) * 48)::integer * 30 as s
    ) as d
    cross join lateral unnest(
        case when d.reach < 0.7 then '{WORLD}'
             when d.reach < 0.9 then '{UKIRELAND,EUROPE}' else '{UKIRELAND}' end::text[]
    ) as t (code)
    cross join lateral (
        select daterange(d.s, d.s + 5475) as period where seed_draw('hole' || w.work_id) >= 0.2
        union all
        select daterange(d.s, d.s + 2700) where seed_draw('hole' || w.work_id) < 0.2
        union all
        select daterange(d.s + 2900, d.s + 7000) where seed_draw('hole' || w.work_id) < 0.2
    ) as p
    where w.kind <> 'season'
    order by w.work_id, t.code, p.period;
end;
$$;

create function seed_deals(p_from integer, p_to integer, p_today date) returns table (
    outcome text, deals bigint
)
language plpgsql
as $$
declare
    i integer;
    v_work integer;
    v_works integer := (select count(*) from work);
    v_territory text;
    v_media text;
    v_start date;
    v_years integer;
    v_exclusive boolean;
    v_deal integer;
    v_outcomes text[] := '{}';
begin
    for i in p_from .. p_to loop
        v_work := 1 + floor(seed_draw('work' || i) * v_works);
        v_territory := seed_pick('territory' || i, array[
            'GB', 'GB', 'UKIRELAND', 'UKIRELAND', 'NORDICS', 'NORDICS', 'BENELUX', 'DACH', 'DACH',
            'IBERIA', 'CEE', 'FR', 'IT', 'US', 'NORTHAMERICA', 'LATAM', 'AU', 'ASIAPACIFIC', 'MEA',
            'EUROPE', 'WORLD', 'DE', 'JP', 'ES'
        ]);
        v_media := seed_pick('media' || i, array[
            'SVOD', 'SVOD', 'SVOD', 'FREETV', 'FREETV', 'PAYTV', 'PAYTV', 'AVOD', 'AVOD', 'TVOD',
            'DISC', 'HOME', 'SUBSCRIPTION', 'FREE', 'CINEMA', 'AIRLINE'
        ]);
        v_start := date '2024-01-01' + floor(seed_draw('from' || i) * 60)::integer * 30;
        v_years := 1 + floor(seed_draw('years' || i) * 4);
        v_exclusive := seed_draw('exclusive' || i) < 0.4;
        begin
            v_deal := create_deal(
                1 + floor(seed_draw('licensee' || i) * 40)::integer,
                case when v_territory in ('GB', 'UKIRELAND') then 'UK'
                     when v_territory in ('US', 'NORTHAMERICA', 'LATAM') then 'AMERICAS'
                     when v_territory in ('AU', 'JP', 'ASIAPACIFIC', 'MEA', 'WORLD') then 'REST'
                     else 'EUROPE' end,
                jsonb_build_array(jsonb_strip_nulls(jsonb_build_object(
                    'work', v_work, 'territory', v_territory, 'media', v_media,
                    'from', v_start, 'to', v_start + 365 * v_years,
                    'exclusive', v_exclusive,
                    'fee_pence', (1 + floor(seed_draw('fee' || i) * 60))::bigint * 100000,
                    'max_runs', case when v_media in ('FREETV', 'PAYTV')
                                     then 2 + floor(seed_draw('runs' || i) * 5)::integer end,
                    'holdbacks', case when v_exclusive and v_media in ('PAYTV', 'SVOD')
                        then '[{"media": "FREE", "days_before": 30, "days_after": 365}]'::jsonb end
                )))
            );
            if seed_draw('path' || i) < 0.88 then
                perform sign_deal(v_deal, p_today);
                v_outcomes := v_outcomes || 'signed'::text;
            else
                perform offer_deal(v_deal, 1 + floor(seed_draw('hold' || i) * 40)::integer, p_today);
                v_outcomes := v_outcomes || 'on hold'::text;
            end if;
        exception
            when exclusion_violation then
                v_outcomes := v_outcomes || 'refused: clashes with another deal'::text;
            when raise_exception then
                v_outcomes := v_outcomes || 'refused: rights not held'::text;
        end;
    end loop;
    return query
    select o, count(*) from unnest(v_outcomes) as o group by o order by count(*) desc;
end;
$$;

-- Broadcasters' reports up to today, and quarterly payments. A few showings fall after the licence.
create function seed_activity(p_today date) returns void
language plpgsql
as $$
declare
    v_licensee integer;
begin
    for v_licensee in select licensee_id from licensee order by licensee_id loop
        perform report_transmissions(v_licensee, (
            select coalesce(jsonb_agg(jsonb_build_object(
                'ref', 'L' || l.line_id || '-' || t.code || '-' || n,
                'work', wl.work_id, 'country', t.code, 'media', m.code,
                'shown_at', (
                    lower(l.period) + floor(
                        seed_draw(concat_ws('-', 'day', l.line_id, t.code, wl.work_id, n / 2))
                        * ((upper(l.period) - lower(l.period)) * 1.02)
                    )::integer + (n % 2) * 3 + time '21:00'
                ) at time zone t.time_zone
            )), '[]')
            from deal as d
            join deal_line as l using (deal_id)
            join work_leaf as wl on wl.ancestor_id = l.work_id
            cross join lateral countries_in(l.territory_id, l.excluded_territories) as c (id)
            join territory as t on t.territory_id = c.id
            join media as m on m.media_id = l.media_id
            cross join lateral generate_series(
                2, 2 * l.max_runs + 1
                   + case when seed_draw('greedy' || l.line_id) < 0.08 then 2 else 0 end
            ) as n
            where d.licensee_id = v_licensee and d.status = 'signed' and l.max_runs is not null
              and upper(l.period) < p_today
        ));
    end loop;
    insert into receipt (deal_id, received_on, amount_pence)
    select d.deal_id, q::date, l.fee_pence / 4 + (d.deal_id % 3)
    from deal as d
    join deal_line as l using (deal_id)
    cross join lateral generate_series(
        lower(l.period)::timestamp, lower(l.period) + interval '9 months', interval '3 months'
    ) as q
    where d.status = 'signed' and q < p_today;
end;
$$;
