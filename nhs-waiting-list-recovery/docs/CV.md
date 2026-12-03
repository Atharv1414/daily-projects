# CV and LinkedIn text

## Project title

**NHS Waiting List Recovery** · Python, SQL (DuckDB), Plotly, JavaScript, Claude tool use ·
https://atharv1414.github.io/nhs-waiting-list-recovery/

## CV bullets (pick 2-3)

- Analysed **30 months of NHS England waiting-time data** (7.1m patients, 500+ providers) and showed the 70% by
  March 2027 target will be missed on current trends (**66.8%** forecast), with four specialties holding **72%** of
  the gap and 31 trusts holding half the trust-level gap.
- Built a **back-tested cohort forecast model** (within about 1 point over six months) and an interactive
  **scenario planner** that reruns it in the browser; found a **targeted package** reaching 70% for **£514m**,
  36% less than buying activity alone (£800m).
- Wrote a **business case**: SMART objectives, stakeholder map, five costed options with ranges, a weighted options
  appraisal with weight-sensitivity testing, risks and benefits.
- Built an **AI analyst agent** (Claude tool use) with eight tools over a DuckDB warehouse and guardrails: read-only
  SQL checked by the database parser, every number traced to a tool result, human approval before saving, and a
  **20-case evaluation suite** including red-team attacks (all pass).
- Added **14 data-quality checks** that reproduce NHS England's published figures within 0.1 points; the build
  stops if any fails (63 automated tests in CI).

## One-line version

Forecast England's 18-week waiting-time target from real NHS data, costed five ways to reach 70% by March 2027, and
built an interactive dashboard and a guarded AI analyst that answers managers' questions from the data.

## LinkedIn post (short)

England hit its 65% waiting-time target in March 2026. Six months later it's stuck at 65.9%, and the next target is
70% by March 2027. Will we make it?

I built a forecast from 30 months of NHS England data: on current trends, March 2027 lands at about 66.8%. Buying
more operations spread like today's activity closes the gap for about £800m. A targeted package (validating the
list, managing referrals, and treating patients at 12-17 weeks in clinical order) gets there for about £514m.

It comes with an interactive dashboard where you can run your own scenarios, and an AI analyst that answers
questions with every number traced to the data.

Dashboard: https://atharv1414.github.io/nhs-waiting-list-recovery/
Code and method: https://github.com/Atharv1414/daily-projects/tree/main/nhs-waiting-list-recovery
