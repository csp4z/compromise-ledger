-- For each vendor that publishes CSAF advisories, one row per CVE of that vendor in KEV, with
-- the earliest of its advisories that covers the CVE (an affected or fixed product) and how
-- many days before CISA's listing the vendor published it. Negative days: the advisory came
-- after the listing. A null advisory: the vendor's CSAF documents don't cover the CVE, which
-- is not the same as the vendor never having published an advisory (on its website, say).
WITH covered AS (
    SELECT
        a.vendor_id,
        cve.cve_id,
        a.tracking_id,
        a.initial_release,
        a.document_url,
        a.provenance AS provenance,
        row_number() OVER (
            PARTITION BY a.vendor_id, cve.cve_id ORDER BY a.initial_release, a.tracking_id
        ) AS nth
    FROM silver.advisories AS a, unnest(a.cve_ids) AS cve(cve_id)
),
kev AS (
    SELECT DISTINCT ON (k.vendor_id, k.cve_id)
        k.vendor_id, k.vendor_slug, k.vendor_name, k.is_security_vendor, k.cve_id,
        k.kev_date_added, k.kev_ransomware_use,
        k.source_url, k.raw_document_id, k.crawled_at, k.confidence, k.license
    FROM gold.kev_vendor_products AS k
    WHERE k.vendor_id IN (SELECT DISTINCT vendor_id FROM silver.advisories)
    ORDER BY k.vendor_id, k.cve_id
)
SELECT
    kev.cve_id,
    kev.vendor_id,
    kev.vendor_slug,
    kev.vendor_name,
    kev.is_security_vendor,
    kev.kev_date_added,
    kev.kev_ransomware_use,
    c.tracking_id AS advisory_tracking_id,
    c.initial_release AS advisory_released,
    c.document_url AS advisory_url,
    kev.kev_date_added - CAST(c.initial_release AS DATE) AS days_advisory_before_kev,
    -- Provenance: the KEV link, plus the advisory where there is one.
    concat_ws(';', kev.source_url, c.provenance.source_url) AS source_urls,
    concat_ws(';', kev.raw_document_id, c.provenance.raw_document_id) AS raw_document_ids,
    greatest(kev.crawled_at, c.provenance.crawled_at) AS crawled_at,
    least(kev.confidence, coalesce(c.provenance.confidence, kev.confidence)) AS confidence,
    concat_ws(';', kev.license, c.provenance.license) AS licenses
FROM kev
LEFT JOIN covered AS c ON c.vendor_id = kev.vendor_id AND c.cve_id = kev.cve_id AND c.nth = 1
ORDER BY kev.vendor_slug, kev.kev_date_added DESC, kev.cve_id
