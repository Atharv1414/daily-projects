-- The impairment calculation, defined once. The monthly snapshot calls it with today's inputs and
-- the movement analysis calls it with a mixture of last month's and this month's.

-- A significant increase in credit risk: PD at least 2.5 times that at origination and at least
-- one percentage point higher.
create or replace macro risk_has_risen(pd_12m, origination_pd) as
pd_12m >= 2.5 * origination_pd and pd_12m - origination_pd >= 0.01;

create or replace macro stage_of(in_default, days_past_due, pd_12m, origination_pd) as
case
    when in_default then 3
    when days_past_due >= 30 or risk_has_risen(pd_12m, origination_pd) then 2
    else 1
end;

-- The part of an unused card limit that a customer in trouble is likely to draw.
create or replace macro drawable(balance, credit_limit, conversion) as
conversion::double * greatest(credit_limit::double - balance::double, 0);

-- Amount owed at default. The card is blocked once the account is in stage 3.
create or replace macro exposure_at_default(stage, balance, undrawn) as
balance::double + case when stage = 3 then 0.0 else undrawn end;

-- Chance of default over a horizon, from a 12-month PD, assuming a constant yearly hazard.
create or replace macro pd_over(pd_12m, years) as
1 - pow(1 - least(pd_12m, 0.999999), years);

-- Years of exposure that count: one year in stage 1, the rest of the life in stage 2.
create or replace macro horizon(stage, life_years) as
case stage when 1 then least(1.0, life_years) when 2 then life_years else 0.0 end;

-- Expected credit loss: probability-weighted over the scenarios, discounted from mid-horizon.
create or replace macro ecl(stage, balance, undrawn, pd_12m, lgd, life_years, rate, scenarios) as
list_sum(
    list_transform(
        scenarios,
        lambda s: s.w
        * case
            when stage = 3 then 1.0
            else pd_over(pd_12m * s.pd_x, horizon(stage, life_years))
                * pow(1 + rate, -horizon(stage, life_years) / 2)
        end
        * least(lgd * s.lgd_x, 1.0)
    )
) * exposure_at_default(stage, balance, undrawn);

-- Scenario-weighted 12-month PD, the figure that default rates are compared with.
create or replace macro weighted_pd(pd_12m, scenarios) as
list_sum(list_transform(scenarios, lambda s: s.w * least(pd_12m * s.pd_x, 1.0)));
