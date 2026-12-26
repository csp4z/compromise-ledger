-- How fresh each source is: its latest crawl and parse, and the last ones that yielded data
-- (what the health checks in checks.py call good). The runner passes in the sources that still
-- have a crawler, without the runs' error text, which is never published.
WITH runs AS (
    SELECT
        source_id,
        kind,
        started_at,
        records,
        -- A run that finished but found nothing is not good.
        CASE
            WHEN status != 'failed' AND (CASE kind WHEN 'crawl' THEN documents ELSE records END) = 0
                THEN 'empty'
            ELSE status
        END AS outcome
    FROM ops.crawl_runs
    WHERE kind IN ('crawl', 'parse')
)
SELECT
    source_id,
    max(started_at) FILTER (WHERE kind = 'crawl') AS last_crawl_at,
    arg_max(outcome, started_at) FILTER (WHERE kind = 'crawl') AS last_crawl_status,
    max(started_at) FILTER (WHERE kind = 'crawl' AND outcome IN ('succeeded', 'partial'))
        AS last_good_crawl_at,
    max(started_at) FILTER (WHERE kind = 'parse') AS last_parse_at,
    arg_max(outcome, started_at) FILTER (WHERE kind = 'parse') AS last_parse_status,
    max(started_at) FILTER (WHERE kind = 'parse' AND outcome = 'succeeded') AS last_good_parse_at,
    arg_max(records, started_at) FILTER (WHERE kind = 'parse' AND outcome = 'succeeded') AS records
FROM runs
GROUP BY source_id
ORDER BY source_id
