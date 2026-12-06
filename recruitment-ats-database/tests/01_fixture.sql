-- A small, fully known world for the behaviour tests, loaded before every test file inside
-- the same rolled-back transaction. pg_temp.fx('name') returns a fixture id.
create temporary table fx (key text primary key, id bigint not null);

create function pg_temp.fx(p_key text) returns bigint
language sql
stable
as $$
    select id from fx where key = p_key;
$$;

with c as (
    insert into client (name, sector, fee_percent)
    values ('Fixture Fintech', 'Financial services', 20.00)
    returning client_id
)

insert into fx select
    'client' as key,
    client_id
from c;

with t as (insert into team (name) values ('Fixture Team') returning team_id)

insert into fx select
    'team' as key,
    team_id
from t;
with t as (insert into team (name) values ('Other Team') returning team_id)

insert into fx select
    'other_team' as key,
    team_id
from t;

insert into app_user (full_name, email, role, team_id, client_id) values
('Rae Recruiter', 'rae@fixture.example', 'recruiter', pg_temp.fx('team'), null),
('Sol Recruiter', 'sol@fixture.example', 'recruiter', pg_temp.fx('team'), null),
('Oti Outsider', 'oti@fixture.example', 'recruiter', pg_temp.fx('other_team'), null),
('Hana Manager', 'hana@fixture.example', 'hiring_manager', null, pg_temp.fx('client')),
('Ivo Panel', 'ivo@fixture.example', 'hiring_manager', null, pg_temp.fx('client'));

insert into fx
select
    split_part(email, '@', 1) as key,
    user_id
from app_user
where email like '%@fixture.example';

-- Skills: FX Engineering > FX Languages > FX Rust, FX Go; FX Engineering > FX Kubernetes.
insert into skill (name) values ('FX Engineering');
insert into skill (name, parent_id)
select
    v.name,
    s.skill_id
from (values ('FX Languages'), ('FX Kubernetes')) as v (name)
cross join skill as s
where s.name = 'FX Engineering';
insert into skill (name, parent_id)
select
    v.name,
    s.skill_id
from (values ('FX Rust'), ('FX Go')) as v (name)
cross join skill as s
where s.name = 'FX Languages';

insert into fx
select
    'sk_' || lower(replace(name, 'FX ', '')) as key,
    skill_id
from skill
where name like 'FX %';

insert into candidate (
    full_name, email, phone, postcode_area, headline, cv_text, right_to_work,
    expected_salary, notice_weeks
) values
(
    'Ada Quillfeather', 'Ada.Quill+jobs@Gmail.com', '07700 900111', 'LS',
    'Rust systems engineer',
    'Built a low-latency payments switch in Rust. Led a migration from Kafka to NATS.',
    true, 52000, 4
),
(
    'Bram Oduya', 'bram@outlook.com', '+44 7700 900222', 'M', 'Go backend developer',
    'Payments APIs in Go and Kubernetes operators. Some Rust tooling.', true, 61000, 12
),
(
    'Cleo Varga', 'cleo@icloud.com', '0044 7700 900333', 'LS', 'Rust engineer',
    'Rust embedded firmware for smart meters.', false, 50000, 4
);

insert into fx
select
    lower(split_part(full_name, ' ', 1)) as key,
    candidate_id
from candidate
where full_name in ('Ada Quillfeather', 'Bram Oduya', 'Cleo Varga');

insert into candidate_skill (candidate_id, skill_id, years) values
(pg_temp.fx('ada'), pg_temp.fx('sk_rust'), 6),
(pg_temp.fx('ada'), pg_temp.fx('sk_kubernetes'), 1),
(pg_temp.fx('bram'), pg_temp.fx('sk_go'), 4),
(pg_temp.fx('bram'), pg_temp.fx('sk_kubernetes'), 3),
(pg_temp.fx('bram'), pg_temp.fx('sk_rust'), 0.5),
(pg_temp.fx('cleo'), pg_temp.fx('sk_rust'), 3);

-- An open requisition with a knock-out rule (3+ years) and one opening, owned by Rae's team.
insert into requisition (
    client_id, hiring_manager_id, owner_id, title, description, postcode_area,
    salary_min, salary_max, openings, status, screening_rules
) values (
    pg_temp.fx('client'), pg_temp.fx('hana'), pg_temp.fx('rae'), 'Payments Platform Engineer',
    'Rust or Go engineer for card payments.', 'LS', 50000, 60000, 1, 'open',
    '[{"question": "years_experience", "op": "gte", "value": 3}]'
);

-- A second requisition owned by the other team.
insert into requisition (
    client_id, hiring_manager_id, owner_id, title, salary_min, salary_max, status
) values (
    pg_temp.fx('client'), pg_temp.fx('ivo'), pg_temp.fx('oti'), 'Data Analyst', 40000, 48000, 'open'
);

insert into fx
select
    case title when 'Data Analyst' then 'req_other' else 'req' end as key,
    requisition_id
from requisition
where client_id = pg_temp.fx('client');

insert into requisition_skill (requisition_id, skill_id, must_have, min_years, weight) values
(pg_temp.fx('req'), pg_temp.fx('sk_languages'), true, 2, 3),
(pg_temp.fx('req'), pg_temp.fx('sk_kubernetes'), false, 2, 1);

-- Walks an application forward to the given stage, one step at a time.
create function pg_temp.to_stage(p_app bigint, p_stage application_stage) returns void
language plpgsql
as $$
declare
    v_step application_stage;
begin
    foreach v_step in array array['screening', 'shortlisted', 'interview']::application_stage [] loop
        exit when (select stage from application where application_id = p_app) = p_stage;
        perform move_application(p_app, v_step, null, clock_timestamp());
    end loop;
end;
$$;
