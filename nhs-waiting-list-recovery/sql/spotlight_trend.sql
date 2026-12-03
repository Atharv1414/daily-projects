-- Neurology, dermatology and rheumatology (where UCB's medicines are used): monthly list, 18-week share and 52-week waits.
SELECT p.month, sp.name AS specialty, SUM(p.waiting) AS waiting, SUM(p.under_18) / SUM(p.waiting) AS pct_18,
       SUM(p.over_52) AS over_52
FROM provider_month p JOIN specialties sp USING (specialty)
WHERE p.specialty IN ('C_400', 'C_330', 'C_410')
GROUP BY ALL
ORDER BY specialty, p.month
