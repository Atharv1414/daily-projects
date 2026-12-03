-- Each integrated care board (ICB) in the latest month, ranked by 18-week share, with its providers counted.
WITH latest AS (SELECT MAX(month) AS m FROM provider_month)
SELECT pr.icb, COUNT(DISTINCT p.provider) AS providers, SUM(p.waiting) AS waiting,
       SUM(p.under_18) / SUM(p.waiting) AS pct_18, SUM(p.over_52) AS over_52,
       RANK() OVER (ORDER BY SUM(p.under_18) / SUM(p.waiting)) AS rank_worst_first
FROM provider_month p JOIN providers pr USING (provider)
WHERE p.specialty = 'C_999' AND p.month = (SELECT m FROM latest) AND p.waiting > 0
GROUP BY pr.icb
ORDER BY pct_18, icb
