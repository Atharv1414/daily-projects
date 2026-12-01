# Interview notes: GTA VI Launch Economics

## 30-second version

"When GTA VI launched in November 2026, Rockstar announced $3.79 billion of day-one sales. I wanted to know who
actually got that money. I split it into tax, Sony and Microsoft's store fees, retail and Take-Two's share, about
$2.4 billion, and checked it against Take-Two's own outlook from its SEC filing. They don't reconcile: the public
figures imply a quarter 33 to 78% above the outlook. Rather than headline a huge beat, I treated that as a question
and ranked the explanations. I also estimated what streamers earned from 420 million hours of viewing, about
$17 million, measured the attention on Wikipedia against six earlier launches, and ran an event study on the share
price. It's all in an interactive dashboard and an Excel model."

## STAR

- **Situation:** A record launch with one headline number that everyone quoted but nobody broke down.
- **Task:** Work out what the company, the platforms and the streamers each earned, check it against the company's
  own numbers, and measure the launch's effect online, using only public data.
- **Action:**
  - Built a fact register that grades every source: SEC filings A, measurement firms B, press C.
  - Built a revenue split and a streamer-income model with low, base and high assumptions, a Monte Carlo and a
    tornado sensitivity.
  - Pulled Wikipedia pageviews and share prices through APIs and added 16 data-quality checks.
  - Wrote the analyses in SQL on DuckDB as well as Python.
  - Built a quarterly forecast to reconcile with guidance and ran an event study.
  - Delivered an interactive dashboard and an Excel model with live formulas, all tested against the Python model.
- **Result:** A briefing with four recommendations. The headline is that the $3.79bn should be reconciled to Net
  Bookings before anyone uses it in a forecast. The model makes a testable claim that Take-Two's February results will
  check.

## Questions you may be asked

**Why not just use the $3.79bn?** It's what players paid. It includes sales tax and VAT, and Sony and Microsoft
keep 30% of every digital sale. Take-Two's share is about 63%, roughly $2.4bn.

**How do you know your split is right?** I don't know it exactly, so it has a range ($2.26bn to $2.59bn), a Monte
Carlo, and a tornado chart showing no single assumption moves it more than about $100m. Then I cross-checked it
against something independent of my assumptions: Take-Two's own outlook.

**And it didn't match. What did you do?** That's the most important part. Day one alone was more than the outlook
implied for GTA VI's whole quarter, and adding six weeks of sales put the quarter 33-78% above guidance. A company
that knows its pre-orders doesn't usually miss by that much, so the likeliest explanation is that I'm measuring
something different from them: for example, copies sold in console bundles or at discounts may be valued at full
retail in the $3.79bn, while Take-Two books a lower wholesale price. I listed the explanations, said which data
settles it (the February results), and flagged that the retail figure shouldn't be used in a forecast until it's
reconciled.

**How did you estimate what streamers earned?** Hours watched from Streams Charts (420m), split by platform, times
income per hour watched from published benchmarks. The tornado chart shows the Twitch rate drives most of the
uncertainty, and I said so in the limits.

**Where did you use SQL?** I loaded the data into DuckDB and wrote the attention metrics, the launch benchmarks
(window functions, `FILTER` aggregates, ranking) and the whole event study in SQL, including the regression with
`regr_slope`. Tests check the SQL gives exactly the same answers as the Python.

**What was the hardest data problem?** Baldur's Gate 3's Wikipedia views looked far too low. Its page had been
renamed during launch week, so views were split across two titles. I added both together, then added a quality
check that fails if any launch has an implausibly low baseline. I also had to drop Electronic Arts as a peer because
it stopped trading in August 2026, and confirm a 5.7% one-day market fall was real by checking it against three
other indices.

**What is an event study?** It estimates what a share would normally have done given the market's move and treats
the difference as the reaction to news. Results day was +8.4% beyond the market and significant; launch week was
not. Because Take-Two barely tracked the index in 2026, I showed two models and reported where they disagree.

**Why build a dashboard and an Excel model?** Different audiences. Executives want the dashboard and the one-page
briefing; finance wants to audit formulas, so the Excel model has every calculation live with a scenario switch.
Both are tested against the Python model so they can't drift.

**What would you do next?** Re-run against Take-Two's February results to resolve the reconciliation gap, replace
the platform split when Streams Charts publishes it, and add any creator income that streamers disclose.

## Skills this shows

- **Business analysis:** breaking down a headline number, reconciling to company guidance, an assumptions log with
  reasoning, ranked hypotheses, and recommendations.
- **Data analysis:** APIs, data validation, SQL (DuckDB), time series, half-life fitting, benchmarking, event study
  and significance testing, Monte Carlo, sensitivity analysis.
- **Reporting:** an interactive dashboard, an Excel model with formulas, charts with clear titles, and a one-page
  briefing.
- **Judgement:** grading sources, separating facts from estimates, and reporting an inconvenient gap instead of a
  convenient headline.
