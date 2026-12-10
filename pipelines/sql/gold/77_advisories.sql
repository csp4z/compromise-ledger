-- One row per vendor security advisory, from the vendor's CSAF document (ADR 0009): its ID,
-- release dates, TLP, the CVEs it covers, and the vendor's highest CVSS score. No text beyond
-- the title; document_url links to the vendor's document.
-- cve_ids are the CVEs with an affected or fixed product. A VEX document also lists CVEs its
-- products are not affected by (not_affected_cve_ids); a CVE still under investigation is in
-- neither.
SELECT
    a.id AS advisory_id,
    a.vendor_id,
    a.vendor_slug,
    vendor.name AS vendor_name,
    vendor.is_security_vendor,
    a.tracking_id,
    a.title,
    a.status,
    a.version,
    a.initial_release,
    a.current_release,
    a.tlp,
    len(a.cve_ids) AS cves,
    array_to_string(a.cve_ids, ';') AS cve_ids,
    array_to_string(a.not_affected_cve_ids, ';') AS not_affected_cve_ids,
    array_to_string(a.cwe_ids, ';') AS cwe_ids,
    a.cvss_base_score,
    a.cvss_version,
    a.cvss_severity,
    a.document_url,
    a.provenance.source_url AS source_url,
    a.provenance.raw_document_id AS raw_document_id,
    a.provenance.crawled_at AS crawled_at,
    a.provenance.parser_id AS parser_id,
    a.provenance.parser_version AS parser_version,
    a.provenance.confidence AS confidence,
    a.provenance.license AS license
FROM silver.advisories AS a
JOIN silver.vendors AS vendor ON vendor.id = a.vendor_id
ORDER BY a.initial_release DESC, a.vendor_slug, a.tracking_id
