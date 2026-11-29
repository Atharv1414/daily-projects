# Architecture and design notes

## Pipeline

1. **Generate** (`data_generator.py`): 2,500 accounts sign up over Jan 2024 - Dec 2025 (signups grow ~3% a month). Each month an account may churn, expand seats or contract seats. Churn hazard depends on plan, billing term, onboarding and channel; the first three months are riskier; annual accounts can only leave at renewal; Starter's price rose from £12 to £14 per seat in April 2025 with a temporary churn spike.
2. **Validate** (`validation.py`): all data contracts are checked and every failure is reported together, so a bad extract is fixed in one pass.
3. **Analyse**: metrics, cohorts, survival and drivers are independent modules that only take DataFrames, which keeps each one unit-testable with tiny hand-built tables.
4. **Report** (`report.py`): one function runs everything and returns a plain dict, which is printed, saved as JSON and used for the README.

## Decisions and trade-offs

| Decision | Why |
|---|---|
| Monthly snapshot grain (account x month) | It is how billing systems export subscriptions and it makes the MRR bridge a simple comparison of adjacent columns. |
| MRR bridge must reconcile | `opening + new + reactivation + expansion - contraction - churn = closing` is tested on the full dataset; a bridge that does not reconcile is not trusted by finance. |
| NaN for unobservable cohort cells | Filling them with 0 would make recent cohorts look like they churned completely. |
| Churn drivers on account-months, not accounts | "Ever churned" is biased by tenure (older accounts had more time to leave). A discrete-time hazard per account-month compares like with like. |
| Kaplan-Meier written by hand | Shows the method, avoids a heavy dependency, and is verified against a worked example in the tests. |
| Wilson intervals | Behave well for small rates such as Enterprise churn (~1%), where the normal approximation does not. |
| Matplotlib Agg backend | Charts render in CI with no display. |

## Limitations

- Synthetic data: effects are built in, so the analysis demonstrates method rather than discovering new truths.
- The price-rise test is a before/after comparison without a control group; a seasonal effect could contribute. A difference-in-differences against Growth would be the next step.
- Segment effects are univariate; plan and billing are correlated (Enterprise is mostly annual), so a multivariable hazard model would separate them.

## Data dictionary

**accounts**

| Column | Type | Description |
|---|---|---|
| account_id | str | `ACC-00001` style key |
| signup_month | date | First month billed |
| plan | str | Starter, Growth or Enterprise |
| billing | str | Monthly or Annual |
| channel | str | Organic, Paid Search, Partner, Outbound |
| region | str | UK, EU, North America |
| onboarding_completed | bool | Finished the onboarding programme |
| churn_month | date / null | First month no longer billed; null if active at Dec 2025 |

**subscription_snapshots**

| Column | Type | Description |
|---|---|---|
| account_id | str | Foreign key to accounts |
| month | date | Billing month (first of month) |
| plan | str | Plan in that month |
| seats | int | Paid seats (>= 1) |
| mrr | float | Monthly recurring revenue in GBP (annual contracts shown as monthly equivalent) |
