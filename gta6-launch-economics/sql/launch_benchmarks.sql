-- Seven big launches on English Wikipedia, each against its own quiet baseline (days -30 to -8).
WITH per_game AS (
    SELECT
        game,
        any_value(launch)                                         AS launch,
        avg(views) FILTER (WHERE day BETWEEN -30 AND -8)          AS baseline,
        max(views) FILTER (WHERE day BETWEEN -1 AND 3)            AS peak,
        sum(views) FILTER (WHERE day BETWEEN 0 AND 6)             AS launch_week_views,
        max(views) FILTER (WHERE day = 11)                        AS day11_views
    FROM launch_benchmarks
    GROUP BY game
)
SELECT
    game,
    launch,
    baseline,
    peak,
    peak / baseline                                       AS multiple,
    launch_week_views,
    day11_views / peak                                    AS day11_vs_peak,
    rank() OVER (ORDER BY launch_week_views DESC)         AS launch_week_rank,
    launch_week_views / max(launch_week_views) FILTER (WHERE game <> 'Grand Theft Auto VI') OVER ()
                                                          AS vs_best_previous
FROM per_game
ORDER BY launch_week_views DESC;
