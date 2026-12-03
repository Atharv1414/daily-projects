-- Each specialty in the latest month: list, 18-week share, change since March 2026, and its share of the national gap to 70%.
WITH latest AS (SELECT MAX(month) AS m FROM provider_month),
s AS (
    SELECT p.month, p.specialty, SUM(p.waiting) AS waiting, SUM(p.under_18) AS under_18, SUM(p.over_52) AS over_52
    FROM provider_month p
    WHERE p.specialty <> 'C_999' AND p.month IN ((SELECT m FROM latest), '2026-03')
    GROUP BY ALL
),
wide AS (
    SELECT specialty,
           SUM(waiting) FILTER (WHERE month = (SELECT m FROM latest)) AS waiting,
           SUM(under_18) FILTER (WHERE month = (SELECT m FROM latest)) AS under_18,
           SUM(over_52) FILTER (WHERE month = (SELECT m FROM latest)) AS over_52,
           SUM(under_18) FILTER (WHERE month = '2026-03') / SUM(waiting) FILTER (WHERE month = '2026-03') AS pct_18_baseline
    FROM s GROUP BY specialty
)
SELECT w.specialty, sp.name, w.waiting, w.under_18 / w.waiting AS pct_18, w.pct_18_baseline,
       w.under_18 / w.waiting - w.pct_18_baseline AS change_pp, w.over_52,
       CEIL(GREATEST(0.70 * w.waiting - w.under_18, 0)) AS gap_to_70,
       GREATEST(0.70 * w.waiting - w.under_18, 0) / SUM(GREATEST(0.70 * w.waiting - w.under_18, 0)) OVER () AS share_of_gap
FROM wide w JOIN specialties sp USING (specialty)
ORDER BY gap_to_70 DESC, specialty
