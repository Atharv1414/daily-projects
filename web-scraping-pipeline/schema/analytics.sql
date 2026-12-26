-- Price and rating by category
SELECT category, COUNT(*) AS books, ROUND(AVG(price_gbp), 2) AS avg_price,
       ROUND(AVG(rating), 2) AS avg_rating
FROM current_book GROUP BY category HAVING books >= 10 ORDER BY avg_price DESC LIMIT 10;

-- Biggest price moves between consecutive observations
SELECT b.title, m.observed_on, m.previous / 100 AS was, m.price_pence / 100 AS now
FROM (SELECT book_id, observed_on, price_pence,
             LAG(price_pence) OVER (PARTITION BY book_id ORDER BY observed_on) AS previous
      FROM book_price) m
JOIN book b ON b.id = m.book_id
WHERE m.previous IS NOT NULL AND m.previous <> m.price_pence
ORDER BY ABS(CAST(m.price_pence AS SIGNED) - CAST(m.previous AS SIGNED)) DESC LIMIT 10;

-- Pipeline health
SELECT source, status, COUNT(*) AS runs, SUM(rejected) AS rejected, SUM(retries) AS retries
FROM pipeline_run GROUP BY source, status;

-- Books no longer on the site, with the last price seen
SELECT title, category, price_gbp, observed_on AS last_seen
FROM book_status WHERE NOT listed ORDER BY last_seen DESC, title LIMIT 10;

-- Quality checks that failed, and whether someone accepted them
SELECT r.source, r.observed_on, r.kind, q.name, ROUND(q.value, 3) AS value, q.max_value, q.accepted
FROM quality_check q JOIN pipeline_run r ON r.id = q.run_id
WHERE NOT q.passed ORDER BY r.id DESC LIMIT 10;

-- Share of pages that did not need downloading again
SELECT source, observed_on, SUM(unchanged_pages) AS unchanged, SUM(pages) AS pages,
       ROUND(SUM(unchanged_pages) / NULLIF(SUM(pages), 0), 3) AS share
FROM pipeline_run WHERE kind = 'crawl' GROUP BY source, observed_on ORDER BY observed_on DESC LIMIT 10;
