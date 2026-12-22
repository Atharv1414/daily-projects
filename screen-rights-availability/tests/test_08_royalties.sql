-- Splitting money without losing a penny.
select pg_temp.assert_eq(split_pence(100, '{1,1,1}'), '{34,33,33}'::bigint [], 'the spare penny');
select pg_temp.assert_eq(split_pence(-100, '{1,1,1}'), '{-34,-33,-33}'::bigint [], 'a refund');
select pg_temp.assert_eq(split_pence(5, '{0,1}'), '{0,5}'::bigint [], 'no weight, no money');
select pg_temp.assert_eq(split_pence(1, '{1,1,2}'), '{0,0,1}'::bigint [], 'largest remainder');
select pg_temp.assert_eq(
    (
        select count(*) from generate_series(1, 500) as n
        where
            (
                select sum(x)
                from
                    unnest(
                        split_pence(n * 7919, array[n % 7 + 1, n % 11 + 1, 0.1]::numeric [])
                    ) as x
            )
            <> n * 7919
    ), 0::bigint, 'five hundred awkward splits all add up'
);

-- A deal that rests on two producers: one supplied Europe, the other the UK and Ireland.
create temporary table t as select pg_temp.film() as film;
create temporary table a as
select
    pg_temp.own(t.film, 'UKIRELAND', 'ALLMEDIA', '[2025-01-01,2035-01-01)', '{}', 60000, 25) as uk,
    pg_temp.own(t.film, 'EUROPE', 'ALLMEDIA', '[2025-01-01,2035-01-01)', '{}', 0, 20) as eu
from t;
create temporary table d as select create_deal(4, 'EUROPE', jsonb_build_array(
    pg_temp.line(t.film, 'UKIRELAND', 'SVOD', '[2027-01-01,2028-01-01)', true, '{"fee_pence": 3}'),
    pg_temp.line(t.film, 'EUROPE', 'SVOD', '[2027-01-01,2028-01-01)', true, '{"fee_pence": 1}')
)) as deal from t;
select sign_deal(deal) from d;
insert into receipt (deal_id, received_on, amount_pence)
select
    d.deal as deal_id,
    v.received_on,
    v.amount_pence
from d cross join (
    values
    (date '2027-01-10', 80000), (date '2027-04-10', 80001), (date '2027-10-10', -40000)
) as v (received_on, amount_pence);

select pg_temp.assert_eq(
    (
        select string_agg(s.amount_pence::text, ' ' order by s.receipt_id) from receipt_share as s
        where s.acquisition_id = (select a.uk from a)
    ), '60000 60001 -30000', 'money follows the fee, not the number of countries'
);
select pg_temp.assert_eq(
    (
        select string_agg(p.payable_pence::text, ' ' order by p.quarter)
        from producer_statement as p
        where p.acquisition_id = (select a.uk from a)
    ), '0 30001 -22500', 'the advance is recouped first, and a refund claws back'
);
select pg_temp.assert_eq(
    (
        select string_agg(p.recouped_to_date::text, ' ' order by p.quarter)
        from producer_statement as p
        where p.acquisition_id = (select a.uk from a)
    ), '45000 60000 60000', 'recoupment stops at the advance'
);
select pg_temp.assert_eq(
    (
        select sum(p.payable_pence) from producer_statement as p
        where p.acquisition_id = (select a.eu from a)
    ), 24000::numeric, 'with no advance the producer is paid from the first pound'
);
select pg_temp.assert_healthy('every receipt is shared out in full');
