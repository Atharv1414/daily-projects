# Findings

Written by the report command. Every number comes from the run.

## Did the schemes work?

Yes, but by much less than a before-and-after count suggests. The council spent £27.5m on 120 sites. Collisions there afterwards were 40% fewer than in the three years before. Allowing for the county's trend, 29% fewer. Allowing also for how the sites were chosen, **15% fewer** (95% interval -10% to -20%).

## Why the simple count misleads

The council picked the sites with the worst three-year records. Do the same with sites that got nothing, and the worst 60 go on to have 36% fewer collisions, or 24% fewer after allowing for the trend. The empirical Bayes estimate for them is -1% (+8% to -10%), which includes no effect, as it should.

## By type of scheme

| Scheme | Sites | Before and after | Empirical Bayes | 95% interval | Back for each £1 (95% interval) |
|---|---:|---:|---:|---:|---:|
| Junction redesign | 28 | -49% | -26% | -17% to -35% | £1.6 (£1.0 to £2.1) |
| Signal upgrade | 26 | -44% | -25% | -16% to -33% | £5.5 (£3.6 to £7.3) |
| Pedestrian crossing | 37 | -40% | -14% | -5% to -22% | £4.0 (£1.4 to £6.5) |
| Speed cameras | 5 | -46% | -8% | +25% to -33% | £1.3 (-£3.9 to £5.1) |
| Speed-activated sign | 24 | -27% | +5% | +18% to -6% | -£11.3 (-£37.7 to £12.2) |

Preventing one collision is valued at £113,902, from the recent mix of severities. Costs and benefits cover ten years at a 3.5% discount rate.

## Serious injuries

From 2021 the share of collisions recorded as fatal or serious jumped from 17.2% to 22.3% at sites with no scheme. The forms changed, not the roads. On paper, fatal and serious collisions at treated sites changed by -16%. On one consistent basis it was -34%. Neither figure allows for how the sites were chosen.

## Where to build next

The 60 untreated sites with the worst 2020 to 2022 record would be expected to have 723 collisions in the next three years if the record carried on. They had 527. The empirical Bayes list was forecast to have 566 and had 538. The two lists catch almost the same number of collisions. What improves is the forecast that goes into the business case.

## What we did to the data

| Table | Step | Rows |
|---|---|---:|
| collisions | read | 35,963 |
| collisions | re-sent report replaced by the latest copy | 1,047 |
| collisions | dropped: no readable date | 68 |
| collisions | dropped: outside the study years | 0 |
| collisions | severity raised to the worst casualty | 340 |
| collisions | easting and northing swapped back | 558 |
| collisions | dropped: no coordinates | 265 |
| collisions | set aside: no site within 60 m | 6,874 |
| collisions | matched to a site | 27,709 |
| traffic | read | 24,000 |
| traffic | ten times too high, divided by ten | 85 |
| traffic | missing count estimated from the site's other years | 2,853 |
