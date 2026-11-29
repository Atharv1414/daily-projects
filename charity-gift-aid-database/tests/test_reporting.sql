-- Fundraising reports: lapsed donors, retention, streaks, rollups, team trees and the
-- dashboard view.
-- Test Charity's year ends in March, so on 2025-11-29 "this year" began on 2025-04-01.
select record_donation(pg_temp.cid(), 'a1', pg_temp.sid('Ada'), 5000, 'card', '2024-06-01');
select record_donation(pg_temp.cid(), 'a2', pg_temp.sid('Ada'), 5000, 'card', '2025-05-01');
select record_donation(pg_temp.cid(), 'b1', pg_temp.sid('Brian'), 2000, 'card', '2024-07-01');
select record_donation(pg_temp.cid(), 'b2', pg_temp.sid('Brian'), 2000, 'card', '2024-08-01');
select record_donation(pg_temp.cid(), 'b3', pg_temp.sid('Brian'), 2000, 'card', '2024-09-01');
select record_donation(pg_temp.cid(), 'b4', pg_temp.sid('Brian'), 2000, 'card', '2024-11-01');

select pg_temp.assert_eq(
    financial_year_start('2025-11-29', 3::smallint), '2025-04-01'::date, 'March year end'
);
select pg_temp.assert_eq(
    financial_year_start('2025-02-10', 3::smallint), '2024-04-01'::date, 'before April'
);
select pg_temp.assert_eq(
    financial_year_start('2025-11-29', 12::smallint), '2025-01-01'::date, 'December year end'
);

select pg_temp.assert_eq(
    (
        select string_agg(segment || ':' || last_year_pence, ',')
        from lapsed_supporters(pg_temp.cid(), '2025-11-29')
    ),
    'LYBUNT:8000', 'Brian gave last year but not this year; Ada gave this year so is not lapsed'
);
select pg_temp.assert_eq(
    (select string_agg(segment, ',') from lapsed_supporters(pg_temp.cid(), '2027-06-01')),
    'SYBUNT,SYBUNT', 'two years on, both have lapsed for longer'
);

select pg_temp.assert_eq(
    (
        select rate from donor_retention(pg_temp.cid())
        where cohort_year = 2024 and years_later = 1
    ),
    0.500::numeric, 'half of the 2024 cohort gave again in 2025'
);

-- Brian gave in July, August and September (a three-month island), then November alone.
select pg_temp.assert_eq(
    (select months || ' from ' || streak_start from giving_streaks(pg_temp.cid(), 2)),
    '3 from 2024-07-01', 'gaps and islands finds the consecutive months'
);

select pg_temp.assert_eq(
    (
        select amount_pence from income_summary(pg_temp.cid(), '2024-01-01', '2025-12-31')
        where level = 'total'
    ),
    18000::bigint, 'ROLLUP grand total equals the sum of gifts'
);
select pg_temp.assert_eq(
    (
        select count(*) from income_summary(pg_temp.cid(), '2024-01-01', '2025-12-31')
        where level = 'campaign'
    ),
    1::bigint, 'one campaign subtotal row (no campaign)'
);

-- Team tree: Company > Office > Squad. Each team's total includes everything beneath it.
insert into fundraising_team (charity_id, name) values (pg_temp.cid(), 'Company');
insert into fundraising_team (charity_id, parent_team_id, name)
select
    pg_temp.cid() as charity_id,
    team_id as parent_team_id,
    'Office' as name
from fundraising_team
where name = 'Company' and charity_id = pg_temp.cid();
insert into fundraising_team (charity_id, parent_team_id, name)
select
    pg_temp.cid() as charity_id,
    team_id as parent_team_id,
    'Squad' as name
from fundraising_team
where name = 'Office' and charity_id = pg_temp.cid();
insert into fundraising_page (charity_id, team_id, owner_supporter_id, title)
select
    pg_temp.cid() as charity_id,
    team_id,
    pg_temp.sid('Ada') as owner_supporter_id,
    name || ' page' as title
from fundraising_team
where charity_id = pg_temp.cid();
select
    record_donation(
        pg_temp.cid(),
        'page-' || p.page_id,
        pg_temp.sid('Brian'),
        1000 * p.page_id % 7000 + 1000,
        'card',
        '2025-06-01', null, 0, p.page_id
    )
from fundraising_page as p
where p.charity_id = pg_temp.cid();

select pg_temp.assert_eq(
    (
        select total_pence from team_totals(pg_temp.cid())
        where name = 'Company'
    ),
    (
        select sum(amount_pence)::bigint from donation
        where charity_id = pg_temp.cid() and page_id is not null
    ),
    'the top team total includes every sub-team'
);
select pg_temp.assert_eq(
    (
        select depth from team_totals(pg_temp.cid())
        where name = 'Squad'
    ), 2, 'squad is two levels down'
);
select pg_temp.assert_raises(
    format(
        'update fundraising_team set parent_team_id = %s where team_id = %s',
        (
            select team_id from fundraising_team
            where name = 'Squad' and charity_id = pg_temp.cid()
        ),
        (
            select team_id from fundraising_team
            where name = 'Company' and charity_id = pg_temp.cid()
        )
    ),
    '23514', 'a team cannot be moved under its own descendant'
);

-- The dashboard view: refreshed concurrently, filtered by tenant.
select refresh_reporting();
select set_config('app.charity_id', pg_temp.cid()::text, true);
select pg_temp.assert_eq(
    (select sum(amount_pence)::bigint from campaign_daily_v),
    (
        select sum(amount_pence)::bigint from donation
        where charity_id = pg_temp.cid()
    ),
    'the materialised view reconciles to the donations'
);
select pg_temp.assert_eq(
    (select count(distinct charity_id) from campaign_daily_v), 1::bigint,
    'the tenant view shows one charity only'
);
