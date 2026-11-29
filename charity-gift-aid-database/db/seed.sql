-- Synthetic demo data for three fictional charities. Deterministic: setseed() fixes random().
-- Load with:  select seed_demo_data(<supporters per charity>);
-- Everyone here is invented; postcodes have a valid shape but are generated, not looked up.

create or replace function seed_demo_data(p_supporters integer default 2000) returns text
language plpgsql
as $$
declare
    v_first text[] := array[
        'Amelia', 'Oliver', 'Isla', 'Harry', 'Ava', 'Noah', 'Freya', 'Arjun', 'Grace', 'Kofi',
        'Mia', 'Rhys', 'Zara', 'Ewan', 'Leah', 'Tariq', 'Nia', 'Callum', 'Ruby', 'Hamza'
    ];
    v_last text[] := array[
        'Smith', 'Jones', 'Williams', 'Taylor', 'Brown', 'Davies', 'Evans', 'Wilson', 'Thomas',
        'Roberts', 'Khan', 'Patel', 'Campbell', 'Murphy', 'Singh', 'Walker', 'Hughes', 'Okoro'
    ];
    v_areas text[] := array['LS', 'M', 'BS', 'EH', 'CF', 'NE', 'B', 'G', 'SW', 'YO', 'CA', 'PL'];
    v_titles text[] := array['Mr', 'Mrs', 'Ms', 'Miss', 'Dr', 'Mx'];
    v_letters text := 'ABDEFGHJLNPQRSTUWXYZ';
    v_supporters bigint;
    v_donations bigint;
begin
    perform setseed(0.42);
    perform ensure_donation_partitions('2020-01-01', '2026-12-01');

    insert into charity (name, hmrc_reference, registered_number, year_end_month) values
    ('Harbourlight Hospice Trust', 'AB12345', '1190001', 3),
    ('Fellside Mountain Rescue', 'X4821', 'SC090002', 12),
    ('Riverbank Food Network', 'CD67890', '1190003', 8);

    insert into fund (charity_id, name, is_restricted)
    select c.charity_id, f.name, f.restricted
    from charity as c
    cross join (values ('General', false), ('Building appeal', true), ('Equipment', true)) as f (name, restricted);

    insert into campaign (charity_id, code, name, starts_on, ends_on, target_pence)
    select
        c.charity_id,
        k.code,
        k.name,
        k.starts_on,
        k.ends_on,
        k.target
    from charity as c
    cross join (values
        ('GENERAL', 'General giving', date '2020-01-01', null::date, null::bigint),
        ('SPRING-24', 'Spring appeal 2024', date '2024-03-01', date '2024-05-31', 5000000::bigint),
        ('WINTER-24', 'Winter appeal 2024', date '2024-11-01', date '2025-01-31', 8000000::bigint),
        ('CHALLENGE-25', 'Three Peaks challenge 2025', date '2025-04-01', date '2025-09-30', 3000000::bigint)
    ) as k (code, name, starts_on, ends_on, target);

    insert into supporter (charity_id, title, first_name, last_name, house, postcode, email, consent, created_at)
    select
        c.charity_id,
        v_titles[1 + floor(random() * 6)::integer],
        v_first[1 + floor(random() * 20)::integer],
        v_last[1 + floor(random() * 18)::integer],
        case when random() < 0.93 then (1 + floor(random() * 180))::text end,
        case when random() < 0.95 then
            v_areas[1 + floor(random() * 12)::integer] || (1 + floor(random() * 20))::text || ' '
            || floor(random() * 10)::text
            || substr(v_letters, 1 + floor(random() * 20)::integer, 1)
            || substr(v_letters, 1 + floor(random() * 20)::integer, 1)
        end,
        case when random() < 0.7 then 'supporter' || c.charity_id || '-' || g.n || '@example.org' end,
        jsonb_strip_nulls(jsonb_build_object(
            'email', case when random() < 0.55 then jsonb_build_object('granted', random() < 0.85, 'at', '2024-01-15') end,
            'post', case when random() < 0.6 then jsonb_build_object('granted', true, 'at', '2023-06-01') end,
            'phone', case when random() < 0.2 then jsonb_build_object('granted', random() < 0.5, 'at', '2025-02-10') end
        )),
        timestamptz '2020-06-01' + random() * interval '5 years'
    from charity as c
    cross join generate_series(1, p_supporters) as g (n);

    -- About 60% make a Gift Aid declaration; a few are oral and never confirmed, a few are cancelled.
    insert into gift_aid_declaration (charity_id, supporter_id, made_on, method, covers, confirmation_sent_on)
    select
        x.charity_id,
        x.supporter_id,
        x.made_on,
        x.method,
        daterange((x.made_on - interval '4 years')::date, null, '[)'),
        case when x.method <> 'oral' or random() < 0.7 then x.made_on end
    from (
        select
            s.charity_id,
            s.supporter_id,
            (date '2021-01-01' + floor(random() * 1700)::integer) as made_on,
            case when random() < 0.75 then 'online' when random() < 0.7 then 'paper' else 'oral' end as method
        from supporter as s
        where random() < 0.6
    ) as x;

    update gift_aid_declaration
    set cancelled_on = made_on + 400,
        covers = daterange(lower(covers), made_on + 400, '[)')
    where declaration_id % 23 = 0;

    -- Gifts: a long tail of small amounts, a few large ones, about 5% anonymous cash.
    insert into donation (
        charity_id, supporter_id, campaign_id, received_on, amount_pence, method, benefit_pence, is_own_money
    )
    select
        g.charity_id,
        case when g.method = 'cash' and random() < 0.5 then null else g.supporter_id end,
        (
            select k.campaign_id from campaign as k
            where k.charity_id = g.charity_id and g.received_on >= k.starts_on
                and (k.ends_on is null or g.received_on <= k.ends_on)
            order by k.starts_on desc limit 1
        ),
        g.received_on,
        g.amount_pence,
        g.method,
        case when g.amount_pence >= 5000 and random() < 0.04 then g.amount_pence / 3 else 0 end,
        random() > 0.01
    from (
        select
            s.charity_id,
            s.supporter_id,
            (date '2021-01-01' + floor(random() * 1795)::integer) as received_on,
            (array[300, 500, 1000, 1000, 1500, 2000, 2000, 2500, 3000, 5000, 5000, 10000, 25000, 100000])[
                1 + floor(random() * 14)::integer
            ]::bigint * case when random() < 0.003 then 50 else 1 end as amount_pence,
            (array['card', 'card', 'card', 'bank_transfer', 'cash', 'cheque', 'payroll_giving'])[
                1 + floor(random() * 7)::integer
            ] as method
        from supporter as s
        -- The reference to s makes the lateral call correlated, so each supporter gets their
        -- own count. Without it the planner evaluates the series once and reuses it for everyone.
        cross join lateral generate_series(
            1, 1 + floor(random() * random() * 24)::integer + (s.supporter_id * 0)::integer
        ) as n
    ) as g;

    insert into mandate (charity_id, supporter_id, reference, amount_pence, collection_day, starts_on)
    select
        s.charity_id,
        s.supporter_id,
        'DD' || lpad(s.supporter_id::text, 10, '0'),
        (array[500, 1000, 1000, 1500, 2000, 3000])[1 + floor(random() * 6)::integer],
        (array[1, 1, 15, 28])[1 + floor(random() * 4)::integer],
        date '2022-01-01' + floor(random() * 1000)::integer
    from supporter as s
    where random() < 0.15;

    -- A peer-to-peer team tree for the hospice: a company, its offices, and squads in each office.
    insert into fundraising_team (charity_id, parent_team_id, name)
    select 1, null, 'Northgate Logistics';
    insert into fundraising_team (charity_id, parent_team_id, name)
    select 1, t.team_id, o.office
    from fundraising_team as t
    cross join (values ('Leeds office'), ('Hull office'), ('York office')) as o (office)
    where t.name = 'Northgate Logistics';
    insert into fundraising_team (charity_id, parent_team_id, name)
    select 1, t.team_id, t.name || ' squad ' || n
    from fundraising_team as t
    cross join generate_series(1, 2) as n
    where t.parent_team_id is not null;

    insert into fundraising_page (charity_id, team_id, owner_supporter_id, title, target_pence)
    select 1, t.team_id, s.supporter_id, 'Three Peaks for Harbourlight: ' || s.first_name, 50000
    from fundraising_team as t
    cross join lateral (
        select x.supporter_id, x.first_name from supporter as x
        where x.charity_id = 1 order by x.supporter_id offset t.team_id * 3 limit 3
    ) as s;

    insert into donation (charity_id, supporter_id, page_id, campaign_id, received_on, amount_pence, method)
    select
        1,
        s.supporter_id,
        p.page_id,
        (select k.campaign_id from campaign as k where k.charity_id = 1 and k.code = 'CHALLENGE-25'),
        date '2025-05-01' + floor(random() * 120)::integer,
        (array[1000, 2000, 2500, 5000])[1 + floor(random() * 4)::integer],
        'card'
    from fundraising_page as p
    cross join lateral (
        select x.supporter_id from supporter as x
        where x.charity_id = 1 and x.supporter_id <> p.owner_supporter_id order by random() limit 8
    ) as s;

    perform refresh_reporting(false);
    select count(*) into v_supporters from supporter;
    select count(*) into v_donations from donation;
    analyze;
    return format('%s supporters, %s donations', v_supporters, v_donations);
end;
$$;
