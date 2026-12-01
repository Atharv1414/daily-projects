# Assumptions

Every estimated number, with low / base / high values and the reasoning. 'Low' is the low outcome for the thing being estimated. Change them on the **Inputs** sheet of `reports/gta6_launch_economics.xlsx` (scenario switch in C3) or in `src/gta6_launch/assumptions.py`.

| Assumption | Low | Base | High | Unit | Why |
|---|---:|---:|---:|---|---|
| `tax_share` | 0.09 | 0.07 | 0.05 | share of retail | Sales tax / VAT inside the retail figure. US prices exclude tax; European, UK and most other prices include VAT of about 20%. If 35-55% of spend is in VAT-inclusive markets, tax is 5-9%. |
| `digital_share` | 0.7 | 0.78 | 0.85 | share of sales | Share of copies bought from digital stores. Boxed copies contain only a download code; console games sold 60-75% digitally before GTA VI, and launch-day buyers skew digital. |
| `platform_fee` | 0.3 | 0.3 | 0.27 | share of digital sales | Store fee kept by Sony or Microsoft on digital sales. The standard is 30%; the largest publishers are reported to negotiate slightly less. |
| `physical_keep` | 0.55 | 0.6 | 0.65 | share of boxed sales | Publisher share of a boxed copy's pre-tax price after the retailer margin (about 25%) and the console maker's per-unit royalty. |
| `ultimate_share` | 0.45 | 0.35 | 0.25 | share of copies | Share of buyers choosing the $99.99 Ultimate Edition. More Ultimate buyers means fewer copies for the same money, so the 'low units' case has the highest share. |
| `price_index` | 1 | 0.95 | 0.9 | x US price | Average pre-tax price outside the US relative to the US list price (regional pricing in Latin America, Asia and Eastern Europe pulls it below 1). |
| `baseline_ex_gta6` | 1760 | 1600 | 1437 | $m | Net Bookings the rest of Take-Two would make in Oct-Dec 2026 without GTA VI. High end: same as Oct-Dec 2025 ($1.76bn). Low end: that figure cut by the 18% fall Take-Two reported for Jul-Sep 2026 ($1.44bn). Ordered so that 'low' gives the lowest implied GTA VI figure. |
| `rate_twitch` | 0.02 | 0.04 | 0.08 | $ per hour watched | Creator income from subscriptions, Bits and ads per hour watched on Twitch. Published benchmarks run from $0.02 (small channels) to $0.10 (large, ad-running channels). |
| `rate_youtube` | 0.015 | 0.035 | 0.07 | $ per hour watched | Creator income from ads, Super Chat and memberships per hour watched on YouTube live. Live streams earn less per hour than edited video. |
| `rate_kick` | 0.02 | 0.045 | 0.09 | $ per hour watched | Creator income per hour watched on Kick: creators keep 95% of subscriptions, and Kick pays hourly incentives to eligible creators. |
| `youtube_share_top` | 0.6 | 0.7 | 0.8 | share | Share of TheBurntPeanut's launch-week hours that were on YouTube ('the majority', per Streams Charts); the rest on Twitch. |
| `ads_per_hour` | 2 | 4 | 6 | 30-second ads per hour | How many 30-second video ads one hour of attention is worth if bought instead. TV carries about 12 minutes of ads per hour; online video carries far fewer. |
| `cpm` | 10 | 20 | 30 | $ per 1,000 ads | Cost of 1,000 online video ad impressions aimed at young adult gamers. |
