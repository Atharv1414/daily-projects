-- England by month: list size, 18-week share, long waits, and the flows that change the list (other_removals = referrals - treatments - change in list).
WITH t AS (
    SELECT month,
           SUM(waiting) AS waiting,
           SUM(under_18) AS under_18,
           SUM(over_52) AS over_52,
           SUM(over_65) AS over_65,
           SUM(new_periods) AS new_periods,
           SUM(stops_admitted + stops_non_admitted) AS stops
    FROM provider_month
    WHERE specialty = 'C_999'
    GROUP BY month
)
SELECT month, waiting, under_18, under_18 / waiting AS pct_18, over_52, over_65, new_periods, stops,
       waiting - LAG(waiting) OVER (ORDER BY month) AS change,
       new_periods - stops - (waiting - LAG(waiting) OVER (ORDER BY month)) AS other_removals
FROM t
ORDER BY month
