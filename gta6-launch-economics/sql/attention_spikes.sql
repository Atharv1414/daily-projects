-- Launch spike for each English Wikipedia article: October baseline, peak in the launch window,
-- peak multiple and extra views above baseline.
WITH baseline AS (
    SELECT article, avg(views) AS baseline
    FROM en_articles
    WHERE date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31'
    GROUP BY article
),
launch_window AS (
    SELECT * FROM en_articles
    WHERE date BETWEEN DATE '2026-11-17' AND DATE '2026-11-30'
)
SELECT
    w.article,
    b.baseline,
    max(w.views)                               AS peak,
    arg_max(w.date, w.views)                   AS peak_date,
    max(w.views) / b.baseline                  AS multiple,
    sum(greatest(w.views - b.baseline, 0))     AS excess
FROM launch_window AS w
JOIN baseline AS b USING (article)
GROUP BY w.article, b.baseline
ORDER BY multiple DESC;
