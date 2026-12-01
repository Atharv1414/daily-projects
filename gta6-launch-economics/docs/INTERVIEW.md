# Interview notes: GTA VI Launch Economics

## 30-second version

"When GTA VI launched in November 2026, Rockstar announced $3.79 billion of day-one sales. I wanted to know who
actually got that money, how much the streamers made, and what the launch did to the internet. I split the $3.79bn
into tax, Sony and Microsoft's store fees, retail and Take-Two's share, which is about $2.4 billion. Then I checked
it against Take-Two's own outlook: day one alone was more than the whole quarter its guidance implied for GTA VI,
so the outlook looks conservative. Streamers earned about $17 million from 420 million hours watched, under a cent
for every dollar Take-Two made. I also measured the attention on Wikipedia and ran an event study on the share
price, and found investors reacted to the pre-order news, not the launch itself."

## STAR

- **Situation:** A record launch with one headline number ($3.79bn) that everyone quoted but nobody broke down.
- **Task:** Work out what the company, the platforms and the streamers each earned, and measure the launch's
  effect online, using only public data.
- **Action:** Built a fact register that grades every source (SEC filings A, measurement firms B, press C); built a
  revenue split and a streamer-income model with low/base/high assumptions and a 20,000-run Monte Carlo; pulled
  Wikipedia pageviews and share prices through APIs; compared the launch with six earlier big games; ran an event
  study with two models; built an Excel model with live formulas and a scenario switch, tested against Python.
- **Result:** A one-page briefing with four recommendations: expect Take-Two to beat its quarterly outlook, use a
  paid creator programme because creator coverage was worth twice what creators were paid, stagger pre-loads, and
  the three data points that would most improve the estimates.

## Questions you may be asked

**Why not just use the $3.79bn?** Because it's what players paid. It includes sales tax and VAT, and Sony and
Microsoft keep 30% of every digital sale. Take-Two's share is about 63%, roughly $2.4bn. Using the headline number
would overstate the company's income by about $1.4bn.

**How do you know your split is right?** I don't know it exactly, so I gave a range ($2.26bn to $2.59bn) and ran a
Monte Carlo. The range is narrow because the biggest deductions, the 30% store fee and VAT rates, are well known.
Then I cross-checked against Take-Two's own outlook from its SEC filing, which is independent of my assumptions.

**What was the most interesting finding?** That day one alone, after fees, is 116-150% of what Take-Two's own
quarterly outlook implied for GTA VI. Either the guidance was conservative or pre-orders are booked differently
than I assumed, and I wrote down which data will settle it: the February results.

**How did you estimate what streamers earned?** Hours watched from Streams Charts (420m), split by platform, times
income per hour watched from published benchmarks, with a wide range. I was explicit that this is the weakest
estimate, and excluded sponsorships because there is no public data.

**Why Wikipedia?** It's free, daily, public, separates people from bots, and goes back to 2015, so I could compare
GTA VI with launches like Red Dead Redemption 2 and Cyberpunk 2077 on the same measure. One data problem: Baldur's
Gate 3's page was renamed during its launch, so its views were split across two titles; I found it because its
numbers looked far too low, and added both together.

**What is an event study?** It estimates what a share would normally have done given the market's move, and
treats the difference as the reaction to news. Results day was +8.4% beyond the market and statistically
significant; launch week was not. I showed two models because Take-Two barely tracked the index this year, and I
reported where they disagree instead of choosing the one I liked.

**What would you do next?** Replace the three weakest assumptions when real data arrives: Take-Two's actual GTA VI
Net Bookings in February, Streams Charts' final platform split, and any creator income that streamers disclose.

## Skills this shows

- Business analysis: breaking down a headline number, stakeholder recommendations, checking against a company's
  own guidance, assumptions log with reasoning.
- Data analysis: APIs, data cleaning (renamed pages, a delisted peer), time series, half-life fitting,
  benchmarking, event study and significance testing, Monte Carlo.
- Reporting: Excel model with formulas and a scenario switch, charts with clear titles, one-page briefing.
- Judgement: grading sources, separating facts from estimates, and stating limits.
