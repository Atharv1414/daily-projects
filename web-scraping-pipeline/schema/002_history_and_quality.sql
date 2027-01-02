-- When the pages were fetched, which for a replay is earlier than when the run started.
ALTER TABLE pipeline_run
  ADD COLUMN kind ENUM('crawl','replay') NOT NULL DEFAULT 'crawl' AFTER source,
  ADD COLUMN crawled_at DATETIME(6) NULL AFTER kind,
  ADD COLUMN unchanged_pages INT UNSIGNED NOT NULL DEFAULT 0 AFTER pages;

UPDATE pipeline_run SET crawled_at = started_at;

ALTER TABLE pipeline_run
  MODIFY crawled_at DATETIME(6) NOT NULL,
  ADD COLUMN observed_on DATE AS (DATE(crawled_at)) STORED AFTER crawled_at,
  ADD KEY ix_run_source_status_day (source, status, observed_on),
  ADD KEY ix_run_source_crawled (source, crawled_at);

CREATE TABLE quality_check (
  run_id INT UNSIGNED NOT NULL,
  name VARCHAR(30) NOT NULL,
  value DOUBLE NOT NULL,
  max_value DOUBLE NOT NULL,
  passed BOOLEAN NOT NULL,
  accepted BOOLEAN NOT NULL DEFAULT FALSE,
  PRIMARY KEY (run_id, name),
  CONSTRAINT fk_check_run FOREIGN KEY (run_id) REFERENCES pipeline_run (id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- Every book ever seen, with its latest price. A book is listed unless a later run missed it.
-- Only a run with no failed pages and no rejects counts, because otherwise the book may have
-- been on the page that failed, or be the record that was rejected.
CREATE VIEW book_status AS
SELECT b.id, b.title, c.name AS category, b.rating, p.price_pence / 100 AS price_gbp,
       p.in_stock, p.observed_on,
       p.observed_on >= COALESCE(
         (SELECT MAX(r.observed_on) FROM pipeline_run r
          WHERE r.source = 'books' AND r.status = 'succeeded' AND r.rejected = 0),
         p.observed_on) AS listed
FROM book b
JOIN category c ON c.id = b.category_id
JOIN book_price p ON p.book_id = b.id
 AND p.observed_on = (SELECT MAX(x.observed_on) FROM book_price x WHERE x.book_id = b.id);

CREATE OR REPLACE VIEW current_book AS
SELECT id, title, category, rating, price_gbp, in_stock, observed_on
FROM book_status WHERE listed;
