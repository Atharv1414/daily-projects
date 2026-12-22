-- Who can see and do what. Two logins in different teams, and one in none.
create temporary table t as select pg_temp.owned_film() as film;
create role test_erin login in role rights_sales;
create role test_umar login in role rights_sales;
create role test_nobody login in role rights_sales;
insert into sales_member (login_name, sales_team) values
('test_erin', 'EUROPE'), ('test_umar', 'UK');
create temporary table seen (who text, what text, n bigint);
grant all on seen, t to public;
grant execute on all functions in schema pg_temp to public;

set session authorization test_erin;
insert into seen
select
    'erin' as who,
    'offer' as what,
    sales_offer(
        1, jsonb_build_array(pg_temp.line(t.film, 'FR', 'SVOD', '[2027-01-01,2028-01-01)', true))
    ) as n
from t;
insert into seen
select
    'erin' as who,
    'deals of others' as what,
    count(*) as n
from deal
where sales_team <> 'EUROPE';
insert into seen
select
    'erin' as who,
    'own deals' as what,
    count(*) as n
from deal;
insert into seen
select
    'erin' as who,
    'cells' as what,
    count(*) as n
from rights_cell;
select pg_temp.assert_raises('select * from receipt', '42501', 'sales cannot read payments');
select pg_temp.assert_raises('delete from claim', '42501', 'or touch claims');
select pg_temp.assert_raises('select sign_deal(1)', '42501', 'or sign');
select pg_temp.assert_raises(
    $$select set_deal_status(1, 'signed', null)$$, '42501', 'by any route'
);
select pg_temp.assert_raises('select * from sales_member', '42501', 'or list colleagues');
reset session authorization;

set session authorization test_umar;
insert into seen
select
    'umar' as who,
    'sees the offer' as what,
    count(*) as n
from deal
where deal_id = (
    select s.n from seen as s
    where s.what = 'offer'
);
insert into seen
select
    'umar' as who,
    'sees its lines' as what,
    count(*) as n
from deal_line
where deal_id = (
    select s.n from seen as s
    where s.what = 'offer'
);
select pg_temp.assert_raises(
    $$select sales_withdraw((select n from seen where what = 'offer')::integer, 'mine now')$$,
    'P0002',
    'another team''s deal looks as if it does not exist'
);
select pg_temp.assert_raises($$
    select sales_offer(2, jsonb_build_array(
        pg_temp.line(film, 'FR', 'SVOD', '[2027-06-01,2027-07-01)')
    )) from t
$$, '23P01', 'though a clash with it is still refused');
insert into seen
select
    'umar' as who,
    'free in France' as what,
    count(*) as n
from find_available('FR', 'SVOD', '[2027-06-01,2027-07-01)')
where work_id = (select t.film from t);
reset session authorization;

set session authorization test_nobody;
insert into seen
select
    'nobody' as who,
    'deals' as what,
    count(*) as n
from deal;
select pg_temp.assert_raises(
    $$select sales_offer(1, '[]')$$, '42501', 'someone in no team cannot make offers'
);
reset session authorization;

select pg_temp.assert_eq((
    select n from seen
    where what = 'deals of others'
), 0::bigint, 'own only');
select pg_temp.assert_eq((
    select n > 0 from seen
    where what = 'own deals'
), true, 'sees own deals');
select pg_temp.assert_eq((
    select n > 0 from seen
    where what = 'cells'
), true, 'sees the whole grid');
select pg_temp.assert_eq((
    select n from seen
    where what = 'sees the offer'
), 0::bigint, 'hidden');
select pg_temp.assert_eq((
    select n from seen
    where what = 'sees its lines'
), 0::bigint, 'and lines');
select pg_temp.assert_eq((
    select n from seen
    where what = 'free in France'
), 0::bigint, 'just sold');
select pg_temp.assert_eq((
    select n from seen
    where who = 'nobody'
), 0::bigint, 'no team, no deals');
