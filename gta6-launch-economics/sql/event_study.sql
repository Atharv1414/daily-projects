-- Market-model event study of TTWO against QQQ, entirely in SQL.
-- Estimation window: 120 trading days ending 20 trading days before the first event.
WITH px AS (
    SELECT date,
           max(close) FILTER (WHERE symbol = 'TTWO') AS stock,
           max(close) FILTER (WHERE symbol = 'QQQ')  AS market
    FROM prices
    GROUP BY date
),
r AS (
    SELECT date,
           stock  / lag(stock)  OVER (ORDER BY date) - 1 AS rs,
           market / lag(market) OVER (ORDER BY date) - 1 AS rm
    FROM px
    QUALIFY lag(stock) OVER (ORDER BY date) IS NOT NULL
),
days AS (
    SELECT *, row_number() OVER (ORDER BY date) AS n FROM r
),
events(event, event_date, a, b) AS (
    VALUES
        ('results',  DATE '2026-11-10',  0, 0),
        ('results',  DATE '2026-11-10',  0, 1),
        ('launch',   DATE '2026-11-19', -1, 1),
        ('launch',   DATE '2026-11-19',  0, 6),
        ('launch',   DATE '2026-11-19', -5, 6)
),
first_event AS (
    SELECT min(d.n) AS n FROM days d JOIN events e ON d.date = e.event_date
),
estimation AS (
    SELECT d.* FROM days d, first_event f
    WHERE d.n >= f.n - 20 - 120 AND d.n < f.n - 20
),
model AS (
    SELECT regr_intercept(rs, rm) AS alpha,
           regr_slope(rs, rm)     AS beta,
           count(*)               AS obs
    FROM estimation
),
sigma AS (
    -- residual standard deviation with n - 2 degrees of freedom
    SELECT sqrt(sum(power(e.rs - (m.alpha + m.beta * e.rm), 2)) / (m.obs - 2)) AS sigma
    FROM estimation e, model m
    GROUP BY m.obs
),
abnormal AS (
    SELECT d.date, d.n, d.rs, d.rm, d.rs - (m.alpha + m.beta * d.rm) AS ar
    FROM days d, model m
)
SELECT
    e.event,
    '[' || printf('%+d', e.a) || ', ' || printf('%+d', e.b) || ']'   AS "window",
    count(*)                                                         AS days,
    sum(x.ar)                                                        AS car,
    sum(x.ar) / (s.sigma * sqrt(count(*)))                           AS t,
    any_value(m.alpha)                                               AS alpha,
    any_value(m.beta)                                                AS beta
FROM events e
JOIN days ev ON ev.date = e.event_date
JOIN abnormal x ON x.n BETWEEN ev.n + e.a AND ev.n + e.b
CROSS JOIN sigma s
CROSS JOIN model m
GROUP BY e.event, e.event_date, e.a, e.b, s.sigma
ORDER BY e.event_date, e.a, e.b;
