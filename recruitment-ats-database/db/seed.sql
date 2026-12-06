-- Deterministic synthetic data for demos, tests and benchmarks.
--   select seed_demo_data(1500);   -- about 1,500 candidates, 50 requisitions, 2,000 applications
-- Every value comes from random() after setseed(), so the same size gives the same data.
-- The data is messy on purpose: phone numbers in five formats, Gmail dots and +tags,
-- duplicate people, name typos, missing answers, expired retention dates and a planted
-- shortlisting bias at one client (so the equal-opportunities view has something to find).

create or replace function seed_pick(p_items text []) returns text
language sql
volatile
as $$
    select p_items[1 + floor(random() * cardinality(p_items))::integer];
$$;

create or replace function seed_demo_data(p_candidates integer default 1500) returns text
language plpgsql
as $$
declare
    v_first text [] := array[
        'Amelia', 'Olivia', 'Isla', 'Ava', 'Mia', 'Grace', 'Freya', 'Priya', 'Aisha', 'Zara',
        'Chloe', 'Niamh', 'Sian', 'Fatima', 'Hannah', 'Oliver', 'George', 'Harry', 'Noah', 'Jack',
        'Mohammed', 'Arjun', 'Rhys', 'Callum', 'Kwame', 'Tomasz', 'Liam', 'Ethan', 'Samuel', 'Daniel'
    ];
    v_last text [] := array[
        'Smith', 'Jones', 'Williams', 'Taylor', 'Brown', 'Davies', 'Evans', 'Wilson', 'Thomas',
        'Johnson', 'Roberts', 'Patel', 'Khan', 'Ahmed', 'Singh', 'Walker', 'Wright', 'Thompson',
        'Hughes', 'Edwards', 'Green', 'Lewis', 'Okafor', 'Mensah', 'Nowak', 'Campbell', 'Murphy',
        'MacDonald', 'Clarke', 'Hall'
    ];
    v_areas text [] := array[
        'M', 'LS', 'B', 'BS', 'G', 'EH', 'CF', 'NG', 'S', 'L', 'E', 'N', 'SE', 'MK', 'RG', 'OX',
        'CB', 'NE', 'SR', 'BD', 'HU', 'LE', 'CV', 'PL', 'EX', 'BN', 'SO', 'PO', 'AB', 'DD'
    ];
    v_domains text [] := array['gmail.com', 'outlook.com', 'yahoo.co.uk', 'icloud.com', 'btinternet.com'];
    v_cand_count integer := 0;
    v_app_count integer := 0;
    v_req_count integer := 0;
    v_placements integer := 0;
    v_dupes integer := 0;
    v_skill_ids bigint [];
    v_leaf_ids bigint [];
    v_id bigint;
    v_req record;
    v_app bigint;
    v_at timestamptz;
    v_first_name text;
    v_last_name text;
    v_phone text;
    v_digits text;
    v_gender text;
    v_offer bigint;
    v_recruiters bigint [];
    v_submitter bigint;
    v_answers jsonb;
    v_advance numeric;
    v_hm bigint;
    i integer;
    j integer;
begin
    perform setseed(0.42);

    insert into team (name) values ('Technology'), ('Finance & Operations'), ('Health & Care');

    insert into client (name, sector, fee_percent) values
    ('Hollowbrook Building Society', 'Financial services', 20.00),
    ('Thistlegate Software', 'Technology', 22.00),
    ('Marlow & Fenn Logistics', 'Logistics', 17.50),
    ('Cobblestone Care Group', 'Health and social care', 15.00),
    ('Kestrel Point Energy', 'Energy', 20.00),
    ('Brightwater Academies', 'Education', 15.00);

    -- Four recruiters per team (the first is the team lead), two hiring managers per client.
    for i in 1..12 loop
        insert into app_user (full_name, email, role, team_id)
        values (
            seed_pick(v_first) || ' ' || seed_pick(v_last),
            'recruiter' || i || '@larkspur.example',
            case when i % 4 = 1 then 'team_lead' else 'recruiter' end::user_role,
            (select team_id from team order by team_id offset (i - 1) / 4 limit 1)
        );
    end loop;
    for i in 1..12 loop
        insert into app_user (full_name, email, role, client_id)
        values (
            seed_pick(v_first) || ' ' || seed_pick(v_last),
            'manager' || i || '@client.example',
            'hiring_manager',
            (select client_id from client order by client_id offset (i - 1) / 2 limit 1)
        );
    end loop;
    insert into app_user (full_name, email, role) values ('Ops Admin', 'admin@larkspur.example', 'admin');

    -- Skills taxonomy: families, then specific skills beneath them.
    insert into skill (name) values
    ('Software engineering'), ('Data'), ('Finance'), ('Logistics'), ('Care'), ('Teaching'), ('Energy');
    insert into skill (name, parent_id)
    select v.name, s.skill_id
    from (values
        ('Programming languages', 'Software engineering'), ('Cloud', 'Software engineering'),
        ('Front end', 'Software engineering'), ('SQL', 'Data'), ('Data visualisation', 'Data'),
        ('Machine learning', 'Data'), ('Accounting', 'Finance'), ('Credit risk', 'Finance'),
        ('Regulatory reporting', 'Finance'), ('Warehouse operations', 'Logistics'),
        ('Transport planning', 'Logistics'), ('HGV driving', 'Logistics'),
        ('Nursing', 'Care'), ('Domiciliary care', 'Care'), ('Safeguarding', 'Care'),
        ('Mathematics teaching', 'Teaching'), ('SEND support', 'Teaching'),
        ('Electrical engineering', 'Energy'), ('Smart metering', 'Energy')
    ) as v (name, parent)
    inner join skill as s on s.name = v.parent;
    insert into skill (name, parent_id)
    select v.name, s.skill_id
    from (values
        ('Python', 'Programming languages'), ('C#', 'Programming languages'),
        ('Java', 'Programming languages'), ('TypeScript', 'Programming languages'),
        ('AWS', 'Cloud'), ('Azure', 'Cloud'), ('React', 'Front end'), ('PostgreSQL', 'SQL'),
        ('Power BI', 'Data visualisation'), ('Tableau', 'Data visualisation'),
        ('IFRS 9', 'Credit risk'), ('ACCA', 'Accounting'), ('CIMA', 'Accounting'),
        ('WMS systems', 'Warehouse operations'), ('Forklift (counterbalance)', 'Warehouse operations'),
        ('Class 1 licence', 'HGV driving'), ('Adult nursing (RGN)', 'Nursing'),
        ('Medication administration', 'Domiciliary care'), ('GCSE maths', 'Mathematics teaching'),
        ('18th Edition wiring regs', 'Electrical engineering'), ('SMETS2 installation', 'Smart metering')
    ) as v (name, parent)
    inner join skill as s on s.name = v.parent;

    select array_agg(skill_id order by skill_id) into v_skill_ids from skill where parent_id is not null;
    select array_agg(s.skill_id order by s.skill_id) into v_leaf_ids
    from skill as s where not exists (select 1 from skill as k where k.parent_id = s.skill_id);

    -- Candidates.
    for i in 1..p_candidates loop
        v_first_name := seed_pick(v_first);
        v_last_name := seed_pick(v_last);
        -- A unique synthetic mobile per person (07xxx xxxxxx), written five different ways.
        v_digits := lpad(((i::bigint * 7919 + 13) % 1000000000)::text, 9, '0');
        v_phone := case floor(random() * 5)::integer
            when 0 then '07' || substr(v_digits, 1, 3) || ' ' || substr(v_digits, 4)
            when 1 then '+44 7' || substr(v_digits, 1, 3) || ' ' || substr(v_digits, 4)
            when 2 then '(07' || substr(v_digits, 1, 3) || ') ' || substr(v_digits, 4, 3) || '-' || substr(v_digits, 7)
            when 3 then '0044 7' || v_digits
            else '+44 (0)7' || v_digits
        end;
        insert into candidate (
            full_name, email, phone, postcode_area, headline, cv_text, right_to_work,
            expected_salary, notice_weeks, retain_until, created_at
        )
        values (
            v_first_name || ' ' || v_last_name,
            lower(v_first_name) || case when random() < 0.5 then '.' else '' end || lower(v_last_name)
            || i || '@' || seed_pick(v_domains),
            case when random() < 0.9 then v_phone end,
            seed_pick(v_areas),
            null,
            null,
            random() < 0.95,
            (25000 + floor(random() * random() * 70000))::integer / 500 * 500,
            (array[0, 1, 4, 4, 4, 8, 12])[1 + floor(random() * 7)::integer],
            date '2026-03-01' + floor(random() * 540)::integer,
            timestamptz '2025-01-01' + random() * interval '600 days'
        )
        returning candidate_id into v_id;

        -- Skills: one family focus plus a couple of others, with years of experience.
        insert into candidate_skill (candidate_id, skill_id, years)
        select distinct on (sk) v_id, sk, round((0.5 + random() * random() * 15)::numeric, 1)
        from (
            select v_leaf_ids[1 + floor(random() * cardinality(v_leaf_ids))::integer] as sk
            from generate_series(1, 2 + floor(random() * 5)::integer)
        ) as picks
        on conflict do nothing;

        update candidate as c
        set
            headline = coalesce((
                select s.name || ' specialist, ' || round(max(cs.years)) || ' years'
                from candidate_skill as cs inner join skill as s on cs.skill_id = s.skill_id
                where cs.candidate_id = c.candidate_id
                group by s.name order by max(cs.years) desc limit 1
            ), 'Career changer'),
            cv_text = (
                select string_agg(
                    'Experienced in ' || s.name || ' (' || cs.years || ' years) at '
                    || seed_pick(array['a high street bank', 'an NHS trust', 'a logistics hub',
                        'a SaaS start-up', 'a multi-academy trust', 'an energy supplier',
                        'a care provider']) || '.', ' '
                )
                from candidate_skill as cs inner join skill as s on cs.skill_id = s.skill_id
                where cs.candidate_id = c.candidate_id
            )
        where c.candidate_id = v_id;

        if random() < 0.7 then
            v_gender := seed_pick(array['woman', 'woman', 'man', 'man', 'non_binary', 'prefer_not_to_say']);
            insert into candidate_eo (candidate_id, gender, ethnicity_group, disability, age_band)
            values (
                v_id, v_gender,
                seed_pick(array['white', 'white', 'white', 'asian', 'black', 'mixed', 'other']),
                random() < 0.12,
                seed_pick(array['16-24', '25-34', '25-34', '35-44', '45-54', '55-64'])
            );
        end if;

        -- About 2% re-register: same phone in another format, a name typo and a new email.
        if random() < 0.02 and v_phone is not null then
            insert into candidate (
                full_name, email, phone, postcode_area, right_to_work, expected_salary, notice_weeks
            )
            select
                regexp_replace(full_name, '(.)$', '\1\1'),
                'new.' || lower(v_first_name) || i || '@' || seed_pick(v_domains),
                '07' || v_digits,
                postcode_area, right_to_work, expected_salary, notice_weeks
            from candidate where candidate_id = v_id;
            v_dupes := v_dupes + 1;
        end if;
        v_cand_count := v_cand_count + 1;
    end loop;

    -- Requisitions: one per ~30 candidates, spread over the last 18 months.
    for i in 1..greatest(p_candidates / 30, 6) loop
        select c.client_id into v_id from client as c order by c.client_id offset (i - 1) % 6 limit 1;
        select u.user_id into v_hm
        from app_user as u where u.client_id = v_id order by random() limit 1;
        insert into requisition (
            client_id, hiring_manager_id, owner_id, title, description, postcode_area, remote_ok,
            salary_min, salary_max, openings, status, opened_at, screening_rules
        )
        select
            v_id,
            v_hm,
            (select user_id from app_user where role in ('recruiter', 'team_lead') order by random() limit 1),
            t.title,
            t.title || ' for ' || c.name || '. ' || t.blurb,
            seed_pick(v_areas),
            random() < 0.3,
            t.low,
            (t.low * (1.2 + random() * 0.3))::integer / 1000 * 1000,
            (array[1, 1, 1, 2, 3])[1 + floor(random() * 5)::integer],
            'open',
            timestamptz '2025-06-01' + random() * interval '480 days',
            case
                when random() < 0.5 then
                    jsonb_build_array(jsonb_build_object('question', 'years_experience', 'op', 'gte', 'value', 2))
                else '[]'::jsonb
            end
        from client as c
        cross join lateral (
            select * from (values
                ('Data Engineer', 'Build pipelines in Python and SQL on AWS.', 45000),
                ('Senior C# Developer', 'Modernise lending platforms on Azure.', 60000),
                ('Credit Risk Analyst', 'IFRS 9 models and regulatory reporting.', 42000),
                ('Warehouse Shift Manager', 'Lead a 40-person night shift using a WMS.', 38000),
                ('Registered Nurse', 'Adult nursing in a community care setting.', 34000),
                ('Maths Teacher', 'Teach GCSE maths across Key Stage 4.', 32000),
                ('Smart Meter Engineer', 'Install and commission SMETS2 meters.', 33000),
                ('Power BI Developer', 'Executive dashboards and data models.', 47000),
                ('Class 1 HGV Driver', 'Trunking routes between regional hubs.', 36000),
                ('Management Accountant', 'Month-end, forecasting and CIMA support.', 44000)
            ) as v (title, blurb, low)
            offset floor(random() * 10)::integer limit 1
        ) as t
        where c.client_id = v_id
        returning requisition_id into v_id;

        -- Requirements: two to four skills from the same family as the title, first one a must.
        insert into requisition_skill (requisition_id, skill_id, must_have, min_years, weight)
        select v_id, sk.skill_id, row_number() over () = 1, floor(random() * 4), 1 + floor(random() * 4)::integer
        from (
            select distinct s.skill_id
            from skill as s
            where s.skill_id = any(v_skill_ids)
            order by s.skill_id
            offset floor(random() * (cardinality(v_skill_ids) - 4))::integer limit 2 + floor(random() * 3)::integer
        ) as sk;
        v_req_count := v_req_count + 1;
    end loop;

    select array_agg(user_id order by user_id) into v_recruiters
    from app_user where role in ('recruiter', 'team_lead');

    -- Applications, then a walk down the pipeline with realistic drop-off at each stage.
    for v_req in select * from requisition order by requisition_id loop
        for j in 1..(10 + floor(random() * 50)::integer) loop
            select c.candidate_id into v_id
            from candidate as c
            where c.merged_into is null
            order by c.candidate_id
            offset floor(random() * v_cand_count)::integer limit 1;
            continue when v_id is null;
            v_at := v_req.opened_at + random() * interval '40 days';
            v_answers := case
                when random() < 0.08 then '{}'::jsonb
                else jsonb_build_object('years_experience', floor(random() * 10)::integer)
            end;
            v_submitter := case when random() < 0.4 then v_recruiters[1 + floor(random() * cardinality(v_recruiters))::integer] end;
            begin
                v_app := submit_application(
                    v_id, v_req.requisition_id,
                    case
                        when v_submitter is not null then seed_pick(array['headhunted', 'agency_database', 'linkedin'])
                        else seed_pick(array['careers_site', 'job_board', 'job_board', 'referral'])
                    end::candidate_source,
                    v_answers, v_submitter, v_at
                );
            exception
                when unique_violation or sqlstate 'AT004' then
                    continue;
                when sqlstate 'AT002' then
                    exit;  -- the requisition has been filled
            end;
            v_app_count := v_app_count + 1;
            continue when (select stage from application where application_id = v_app) <> 'applied';

            -- Planted pattern: Thistlegate shortlists women at a lower rate.
            v_advance := case
                when v_req.client_id = (select client_id from client where name = 'Thistlegate Software')
                    and exists (select 1 from candidate_eo where candidate_id = v_id and gender = 'woman')
                    then 0.18
                else 0.45
            end;

            v_at := v_at + (1 + random() * 4) * interval '1 day';
            if random() < 0.75 then
                perform move_application(v_app, 'screening', null, v_at);
            else
                perform move_application(v_app, 'rejected', 'not a match for the role', v_at);
                continue;
            end if;

            v_at := v_at + (1 + random() * 6) * interval '1 day';
            if random() < v_advance then
                perform move_application(v_app, 'shortlisted', null, v_at);
            elsif random() < 0.1 then
                perform move_application(v_app, 'withdrawn', 'took another role', v_at);
                continue;
            else
                perform move_application(v_app, 'rejected', 'stronger candidates shortlisted', v_at);
                continue;
            end if;

            v_at := v_at + (2 + random() * 8) * interval '1 day';
            if random() < 0.6 then
                begin
                    insert into interview (application_id, candidate_id, interviewer_id, slot, kind, status)
                    values (
                        v_app, v_id, v_req.hiring_manager_id,
                        tstzrange(
                            date_trunc('hour', v_at) + interval '1 hour',
                            date_trunc('hour', v_at) + interval '2 hours', '[)'
                        ),
                        'video', 'completed'
                    );
                exception
                    when exclusion_violation then null;
                end;
                perform move_application(v_app, 'interview', 'interview booked', v_at);
            else
                perform move_application(v_app, 'rejected', 'role filled internally', v_at);
                continue;
            end if;

            v_at := v_at + (3 + random() * 10) * interval '1 day';
            if random() < 0.35 and (select status from requisition where requisition_id = v_req.requisition_id) = 'open' then
                perform as_system(false);
                v_offer := extend_offer(
                    v_app,
                    (v_req.salary_min + random() * (v_req.salary_max - v_req.salary_min))::integer,
                    (v_at + interval '35 days')::date, 7, v_at
                );
                v_at := v_at + (1 + random() * 5) * interval '1 day';
                if random() < 0.8 then
                    begin
                        perform accept_offer(v_offer, v_at);
                        v_placements := v_placements + 1;
                    exception
                        when sqlstate 'AT006' then
                            perform decline_offer(v_offer, v_at);
                    end;
                else
                    perform decline_offer(v_offer, v_at);
                end if;
            elsif random() < 0.5 then
                perform move_application(v_app, 'rejected', 'unsuccessful at interview', v_at);
            end if;
        end loop;
    end loop;

    -- A few early leavers, for the rebate report.
    perform record_leaver(p.placement_id, p.start_date + (7 + floor(random() * 120))::integer)
    from placement as p
    where random() < 0.1;

    perform refresh_requisition_pipeline();
    return format(
        '%s candidates (+%s duplicates), %s requisitions, %s applications, %s placements',
        v_cand_count, v_dupes, v_req_count, v_app_count, v_placements
    );
end;
$$;
