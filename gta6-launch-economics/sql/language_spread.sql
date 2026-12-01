-- The GTA VI article in ten language editions: baseline, peak multiple and share of launch-day views.
WITH stats AS (
    SELECT
        lang,
        avg(views) FILTER (WHERE date BETWEEN DATE '2026-10-01' AND DATE '2026-10-31')   AS baseline,
        max(views) FILTER (WHERE date BETWEEN DATE '2026-11-17' AND DATE '2026-11-30')   AS peak,
        max(views) FILTER (WHERE date = DATE '2026-11-19')                                AS launch_day
    FROM gta6_languages
    GROUP BY lang
)
SELECT
    lang,
    baseline,
    peak,
    peak / baseline                                  AS multiple,
    launch_day / sum(launch_day) OVER ()             AS share_of_launch_day
FROM stats
ORDER BY multiple DESC;
