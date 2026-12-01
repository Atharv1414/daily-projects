# Architecture

## Modules

| Module | Job |
|---|---|
| `facts.py` | The fact register: every published number with source, link, date and grade (A/B/C). Nothing calculated lives here. |
| `assumptions.py` | Every estimate as low / base / high with a written reason. "Low" is always the low outcome. |
| `money.py` | The $3.79bn split, implied copies, the check against Take-Two's outlook, streamer income by platform, and the Monte Carlo. Pure functions of (facts, assumptions). |
| `fetch.py` | Downloads Wikipedia pageviews (Wikimedia API) and daily prices (Yahoo chart API) to `data/*.csv`. The only module that touches the network. |
| `attention.py` | Spike metrics (baseline, peak, multiple, extra views, half-life), the launch comparison, language editions, and network arithmetic. |
| `market.py` | Event study: market model on 120 trading days ending 20 days before the first event, plus a beta = 1 check. |
| `workbook.py` | The Excel model. Money and streaming sheets are live formulas pointing at the Inputs and Facts sheets; the attention and market sheets hold values. |
| `charts.py`, `report.py` | Charts and the generated Markdown (briefing, sources, assumptions). |
| `warehouse.py`, `sql/` | DuckDB warehouse (long, tidy tables) and the attention, benchmark, language and event-study analyses in SQL. Tested to match the Python. |
| `sensitivity.py` | One-at-a-time tornado sensitivity for Take-Two's share and streamer income. |
| `forecast.py` | October-December Net Bookings forecast (weekly sales after launch) and the reconciliation with Take-Two's outlook, with Monte Carlo. |
| `quality.py` | 16 data-quality checks; `gta6-launch build` stops if any fail. |
| `dashboard.py`, `web/` | The interactive dashboard: data embedded as JSON, calculations in `web/model.js` (tested in Node against Python). |
| `cli.py` | `gta6-launch fetch / check / summary / sql / build`. |

## Design decisions

- **Facts and estimates are separate types.** A reader can see at a glance which numbers are reported and which
  are mine, and the grade travels with every fact into the workbook and the sources page.
- **Data is committed.** The analysis and tests run offline and give the same answer every time; `fetch` refreshes
  the CSVs when wanted.
- **Generated documents are tested.** `test_generated_docs_are_current` fails if the briefing no longer matches the
  models, and `test_readme_numbers_match_the_model` checks the hand-written README figures.
- **Excel is checked against Python.** The workbook is recalculated with the `formulas` library for all three
  scenarios and compared cell by cell with the Python model.
- **One model, several front ends, one answer.** The money logic lives in Python; the dashboard re-implements it in
  JavaScript so it can recompute in the browser, and the Excel model in formulas so finance can audit it. Tests run
  all three for every scenario and require identical results. The SQL layer does the same for the attention and
  event-study analyses.
- **A gap is reported, not explained away.** The public figures and Take-Two's outlook do not reconcile. The
  forecast module quantifies the gap and the briefing ranks explanations instead of headlining a "beat".
- **Two models where the data is awkward.** Take-Two's returns were almost unrelated to the index in 2026, so the
  event study reports the market model and a beta = 1 model side by side, including where they disagree.

## Publishing

`gta6-launch build` writes `site/index.html`. The live copy is served by the portfolio site
(`Atharv1414.github.io`, folder `public/gta6-launch-economics/`) at
https://atharv1414.github.io/gta6-launch-economics/; after a rebuild, copy the new page there.

## Data problems found and fixed

- **Renamed Wikipedia page:** Baldur's Gate 3's article moved during its launch window, splitting views across two
  titles; a single title gave about 18 views a day. Both titles are now summed.
- **Delisted peer:** Electronic Arts stopped trading in August 2026 (taken private), so it was dropped as a peer.
- **Blocked source:** Streams Charts' pages are behind bot protection, so its figures come from the outlets that
  published them, graded B with those links.
- **Market sell-off during launch week:** the Nasdaq-100 fell 5.7% on 20 November and rose 7.0% on the next trading
  day; the same moves appear in SPY, the S&P 500 and the Nasdaq-100 index, so they are real and the event study
  adjusts for them.
