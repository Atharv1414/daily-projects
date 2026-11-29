-- Tenant isolation and least privilege.
--
-- Every charity-owned table gets the same policy: a row is visible, and may be written, only when
-- its charity_id matches app.charity_id. FORCE applies the policy to the table owner too, so a bug
-- in the application cannot read across charities by running as the owner.

do $$
declare
    t text;
begin
    foreach t in array array[
        'fund', 'campaign', 'supporter', 'fundraising_team', 'fundraising_page',
        'gift_aid_declaration', 'donation', 'donation_intake', 'mandate', 'collection_job',
        'gift_aid_claim', 'gift_aid_adjustment'
    ] loop
        execute format('alter table %I enable row level security', t);
        execute format('alter table %I force row level security', t);
        execute format(
            'create policy tenant_isolation on %I using (charity_id = current_charity()) '
            'with check (charity_id = current_charity())', t
        );
    end loop;
end;
$$;

-- The charity table itself: a tenant sees only its own row.
alter table charity enable row level security;
create policy tenant_isolation on charity using (charity_id = current_charity());

-- Claim lines have no charity_id of their own; they inherit visibility from their claim.
alter table gift_aid_claim_line enable row level security;
create policy tenant_isolation on gift_aid_claim_line using (
    exists (
        select 1 from gift_aid_claim as c
        where c.claim_id = gift_aid_claim_line.claim_id
    )
);

-- Audit rows are visible to the charity they belong to.
alter table audit_log enable row level security;
create policy tenant_isolation on audit_log using (charity_id = current_charity());
create policy tenant_insert on audit_log for insert with check (true);

-- Materialised views cannot carry policies, so the raw view is hidden and exposed through a
-- security-barrier view that filters by tenant.
create view campaign_daily_v with (security_barrier) as
select
    cd.charity_id,
    cd.received_on,
    cd.gifts,
    cd.donors,
    cd.amount_pence,
    cd.gift_aid_pence,
    nullif(cd.campaign_key, 0) as campaign_id
from campaign_daily as cd
where cd.charity_id = current_charity();

revoke all on all tables in schema public from public;
revoke all on all functions in schema public from public;

-- Every role needs the helpers the policies and defaults call.
grant execute on function current_charity(), current_actor(), audit_row(), touch_updated_at(),
gift_aid_covered(bigint, date), gift_aid_reclaim(bigint), gift_aid_benefit_ok(bigint, bigint),
forbid_audit_change(), prevent_team_cycle(), financial_year_start(date, smallint)
to giving_fundraiser, giving_finance, giving_auditor, giving_worker;
grant insert on audit_log to giving_fundraiser, giving_finance, giving_worker;

-- Fundraisers look after supporters and gifts. They cannot see claims or the audit trail.
grant select on charity, fund, campaign, fundraising_team, fundraising_page, campaign_daily_v
to giving_fundraiser;
grant select, insert, update on supporter, gift_aid_declaration, mandate to giving_fundraiser;
grant insert on fundraising_page to giving_fundraiser;
grant select, insert on donation, donation_intake to giving_fundraiser;
grant update (donation_id) on donation_intake to giving_fundraiser;
grant execute on function record_donation(
    bigint, text, bigint, bigint, text, date, bigint, bigint, bigint
),
make_declaration(bigint, date, text, boolean), cancel_declaration(bigint, date),
lapsed_supporters(bigint, date), giving_streaks(bigint, integer), team_totals(bigint)
to giving_fundraiser;

-- Finance can do everything a fundraiser can, plus claims, refunds and erasure.
grant giving_fundraiser to giving_finance;
grant select,
insert,
update on gift_aid_claim,
gift_aid_claim_line,
gift_aid_adjustment to giving_finance;
grant update on donation to giving_finance;
grant select on audit_log, collection_job to giving_finance;
grant execute on function classify_gift_aid(bigint, date), build_gift_aid_claim(bigint, date),
refund_donation(bigint, text), income_summary(bigint, date, date), donor_retention(bigint),
supporter_as_of(bigint, timestamptz)
to giving_finance;

-- Auditors read everything in their tenant and change nothing.
grant select on all tables in schema public to giving_auditor;
revoke select on campaign_daily from giving_auditor;
grant execute on function supporter_as_of(bigint, timestamptz), income_summary(bigint, date, date)
to giving_auditor;

-- The worker only touches the queue, mandates, and the donations it creates.
grant select, update on collection_job, mandate to giving_worker;
grant select, insert on donation, donation_intake to giving_worker;
grant update (donation_id) on donation_intake to giving_worker;
grant select on supporter to giving_worker;
grant update (is_deceased) on supporter to giving_worker;
grant execute on function claim_collection_jobs(text, integer),
complete_collection_job(bigint, text, boolean, text), requeue_stale_jobs(interval),
record_donation(bigint, text, bigint, bigint, text, date, bigint, bigint, bigint)
to giving_worker;

-- The collection worker is one trusted process serving every charity, so it gets a permissive
-- policy of its own on just the tables it works with. Human roles never get this.
do $$
declare
    t text;
begin
    foreach t in array array['collection_job', 'mandate', 'donation', 'donation_intake', 'supporter'] loop
        execute format(
            'create policy worker_all_tenants on %I to giving_worker using (true) with check (true)', t
        );
    end loop;
end;
$$;

grant execute on function schedule_collections(date) to giving_worker;
