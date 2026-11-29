-- Checks on the seeded demo data and on query plans that the design depends on.
select pg_temp.assert_eq(
    (select count(*) > 10000 from donation), true, 'the seed produced a realistic volume'
);
select pg_temp.assert_eq(
    (
        select count(*) from donation
        where supporter_id is not null and not exists (
            select 1 from supporter as s
            where s.supporter_id = donation.supporter_id
        )
    ), 0::bigint, 'every donation points at a real supporter'
);
select pg_temp.assert_eq(
    (
        select count(*)
        from donation as d
        inner join supporter as s on d.supporter_id = s.supporter_id
        where d.charity_id <> s.charity_id
    ),
    0::bigint, 'no donation crosses tenants (composite foreign keys)'
);

create function pg_temp.plan_of(p_sql text) returns text
language plpgsql
as $$
declare
    v_line text;
    v_plan text := '';
begin
    for v_line in execute 'explain (costs off) ' || p_sql loop
        v_plan := v_plan || v_line || E'\n';
    end loop;
    return v_plan;
end;
$$;

select pg_temp.assert_eq(
    (
        select count(*) from regexp_matches(
            pg_temp.plan_of(
                $q$select sum(amount_pence) from donation
                where received_on between '2025-04-01' and '2025-04-30'$q$
            ),
            'donation_y\d{4}m\d{2}', 'g'
        )
    ),
    1::bigint, 'a one-month query scans one partition (pruning)'
);
-- With a few thousand rows a sequential scan can be cheaper, so prove the index is usable.
set local enable_seqscan = off;
select pg_temp.assert_eq(
    pg_temp.plan_of(
        $q$select * from supporter where search @@ websearch_to_tsquery('simple', 'okoro')$q$
    )
    like '%supporter_search_idx%',
    true, 'full-text search can be answered from the GIN index'
);
select pg_temp.assert_eq(
    pg_temp.plan_of(
        $q$select supporter_id from supporter where consent @> '{"post": {"granted": true}}'$q$
    )
    like '%supporter_consent_idx%',
    true, 'consent containment can be answered from the jsonb_path_ops index'
);
reset enable_seqscan;

-- The seeded charities can each build a claim, and every claim reconciles to its lines.
select build_gift_aid_claim(charity_id, '2025-03-31') from charity
where hmrc_reference <> 'ZZ999';
select pg_temp.assert_eq(
    (
        select count(*) from gift_aid_claim as c
        where c.gift_aid_donations_pence <> (
            select coalesce(sum(l.amount_pence), 0)
            from gift_aid_claim_line as l
            where l.claim_id = c.claim_id
        )
    ),
    0::bigint, 'claim totals reconcile to claim lines for every seeded charity'
);
select pg_temp.assert_eq(
    (
        select count(*) from gift_aid_claim_line
        where is_aggregated and amount_pence > 100000
    ),
    0::bigint,
    'no aggregated line exceeds £1,000'
);
