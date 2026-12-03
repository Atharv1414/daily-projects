# Interview notes: NHS Waiting List Recovery

## 30-second version

"England met its 65% waiting-time target in March 2026, but since then it's flat at about 66%, and the next target
is 70% by March 2027. I took 30 months of NHS England data, built a model of the waiting list week by week, and
back-tested it. On current trends we reach about 66.8%, so the target is missed. I costed five options: buying more
operations reaches 70% for about £800m; a targeted package of list validation, referral management and extra
activity for patients at 12-17 weeks gets there for about £514m. I put it in a business case and an interactive
dashboard, and built an AI analyst that answers managers' questions, with guardrails so every number it gives can
be traced to the data."

## STAR

- **Situation:** The 65% interim target was met in March 2026, but the share stalled and long waits started to rise
  again. The 70% target is six months away.
- **Task:** Say whether 70% will be met, where the gap is, and the cheapest credible way to close it, without making
  long waits worse.
- **Action:**
  - Reduced the monthly NHS England extracts to tidy tables and checked them against the published figures.
  - Built a cohort model of the list (105 week bins) and back-tested it against past months.
  - Found where the gap sits: specialties, a Pareto of trusts, a funnel plot, ICBs.
  - Costed five options with ranges and appraised them with weighted criteria, testing how the choice depends on the
    weights.
  - Built an agent with eight tools, guardrails and an evaluation suite.
  - Delivered a nine-tab dashboard with an explanation under every chart.
- **Result:** A recommendation for a £514m targeted package, guarded against gaming, with a review point at the
  January 2027 data. If the share isn't above 68.4% by then, the target is out of reach without more capacity.

## Questions you may be asked

**Why not just extrapolate the trend?** The target is about the *shape* of the list: how many patients are under
18 weeks. That depends on who is treated, not just how many. A cohort model lets me test aiming activity at
different waits, which a trend line can't.

**How do you know the model works?** I back-tested it: start from a past month, feed in what actually happened,
and compare. It's within about 1 point over six months in normal periods. It under-called March 2026 by 2.6 points,
because hospitals pushed for the deadline. I say that openly: the model shows what happens if hospitals keep working
as they have.

**Isn't aiming at patients about to pass 18 weeks gaming the target?** It's the biggest risk, and it's in the risk
register. The package treats in clinical priority order, and I recommend reporting 52- and 65-week waits next to the
18-week share every month so any trade-off shows up.

**Why does the package win the appraisal?** It's the only option besides buying activity that reaches 70%, and it
costs 36% less. Under random weights, among the options that reach the target, it ranks first in 57% of draws.
Buying activity wins when you weight long waits and deliverability heavily. I show that rather than hide it.

**What does the AI agent add, and how do you stop it making things up?** Managers ask ad-hoc questions that would
otherwise take an analyst days. The agent can only use tools over the data; every number in its answer is checked
against tool results, and if any can't be traced it gets one retry, then the answer is flagged. SQL is read-only
with no file access, and saving a briefing needs a person's approval. The 20-case evaluation includes prompt
injection and SQL attacks, and the gold answers come from the analysis code, not the agent's tools.

**What would you do next?** Run the eval with Claude itself rather than the offline planner; add patient-level
clinical priority if the data were available; and re-run at each monthly release to track against the January
review point.

## Numbers to remember

- 65.9% today (September 2026), 7.1m waiting, 113,490 over 52 weeks
- 66.8% forecast for March 2027 if nothing changes
- £800m to buy activity alone; £514m for the targeted package
- 4 specialties = 72% of the gap; 31 trusts = half the trust gap; 120 of 134 large trusts behind
