# CV and LinkedIn text

## Project title

**GTA VI Launch Economics** · Python, SQL (DuckDB), Excel, Plotly · https://atharv1414.github.io/gta6-launch-economics/

## CV bullets (pick 2-3)

- Broke down Rockstar's **$3.79bn** GTA VI day-one sales into tax, platform fees, retail and publisher share
  (**$2.39bn to Take-Two**) using SEC filings, and found the public figures do not reconcile with the company's own
  quarterly outlook (**+33% to +78%**), ranking the explanations and the data that would settle them.
- Built an **interactive dashboard** and an **Excel model with live formulas and a scenario switch**; the SQL
  (DuckDB), JavaScript and Excel versions of the calculations are each **tested against the Python model**
  (57 automated tests).
- Collected **real data through APIs** (Wikipedia pageviews, daily share prices), found and fixed a renamed page
  that had cut one benchmark's launch-week views by 77%, and added 16 automated data-quality checks so it cannot
  happen silently again.
- Estimated creator income from **420m hours** of livestreams (**$16.8m**, range $7.9m-$33.6m) with Monte Carlo
  simulation and tornado sensitivity, showing one unpublished input drives most of the uncertainty.
- Ran a **market-model event study** with t-tests and a robustness model: the share price reacted to pre-order news
  (+8.4% abnormal, t = 3.9), not to launch day.

## One-line version

Analysed the GTA VI launch end to end from public data: revenue breakdown, reconciliation to company guidance,
creator economics, web attention and an event study, delivered as an interactive dashboard, Excel model and
briefing.

## LinkedIn post (short)

GTA VI made $3.79bn on day one. But how much did Rockstar's parent company actually keep, and how much did the
streamers make from 420 million hours of viewing?

I built an analysis from public data (SEC filings, Wikipedia's API, market data) to find out: about $2.4bn for
Take-Two, $0.8bn for Sony and Microsoft, and roughly $17m for streamers. The most interesting result was a gap: the
public figures imply a quarter far above Take-Two's own outlook, which says something about what headline launch
numbers really measure.

Interactive dashboard: https://atharv1414.github.io/gta6-launch-economics/
Code, Excel model and method: https://github.com/Atharv1414/daily-projects/tree/main/gta6-launch-economics
