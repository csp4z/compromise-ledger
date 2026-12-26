"""Writes a small sample export for tests and CI builds: ``make sample-exports``.

``python -m ledger_pipelines.sample SOURCE_EXPORTS_DIR OUT_DIR``. The sample keeps a few
vendors' KEV entries (and the CVEs they reference) plus the small summary tables whole, and is
written with the normal exporter, so its manifest and checksums are real.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

import duckdb
import pyarrow.parquet as pq

from ledger_pipelines.export import ExportTable, Source, export
from ledger_pipelines.stix import build_objects
from ledger_pipelines.stix_versions import publish

VENDORS = ("palo-alto-networks", "fortinet", "sonicwall", "microsoft", "cisco")
ENTRIES_PER_VENDOR = 8


def make_sample(source: Path, out: Path) -> None:
    manifest = json.loads((source / "datasets.json").read_text(encoding="utf-8"))
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    gold = {f["table"] for f in manifest["files"] if f["table"].startswith("gold.")}
    for name in (table.removeprefix("gold.") for table in gold):
        con.register(name, pq.read_table(source / f"{name}.parquet"))
    placeholders = ", ".join("?" for _ in VENDORS)
    con.execute(
        f"""CREATE TABLE sample_kev AS SELECT * FROM kev_vendor_products
            WHERE vendor_slug IN ({placeholders})
            QUALIFY row_number() OVER (PARTITION BY vendor_slug
                                       ORDER BY kev_date_added DESC, cve_id) <= ?""",  # noqa: S608
        [*VENDORS, ENTRIES_PER_VENDOR],
    )
    queries = {
        "vulnerabilities": "SELECT * FROM vulnerabilities WHERE cve_id IN "
        "(SELECT cve_id FROM sample_kev) ORDER BY cve_id",
        "kev_vendor_products": "SELECT * FROM sample_kev ORDER BY kev_date_added DESC, cve_id",
        # Vendors that SEC filers resolve to are kept too: the STIX bundle links the two.
        "vendors": f"SELECT * FROM vendors WHERE slug IN ({placeholders}) "  # noqa: S608
        "OR is_security_vendor OR vendor_id IN "
        "(SELECT target_id FROM entity_links WHERE name_kind = 'sec') "
        "ORDER BY kev_count DESC, slug",
        "security_vendor_summary": "SELECT * FROM security_vendor_summary",
        "security_vendor_kev_monthly": "SELECT * FROM security_vendor_kev_monthly",
        "unresolved_vendor_names": "SELECT * FROM unresolved_vendor_names",
        "vendor_cve_counts": "SELECT * FROM vendor_cve_counts",
        "vendor_signals": f"SELECT * FROM vendor_signals WHERE slug IN ({placeholders}) "  # noqa: S608
        "OR is_security_vendor ORDER BY kev_count DESC, slug",
        "security_vendor_signals": "SELECT * FROM security_vendor_signals",
        "breach_notice_yearly": "SELECT * FROM breach_notice_yearly",
        "breach_notice_groups": "SELECT * FROM breach_notice_groups",
        "entity_links": "SELECT * FROM entity_links",
        "entity_resolution_summary": "SELECT * FROM entity_resolution_summary",
        "breach_notifier_summary": "SELECT * FROM breach_notifier_summary",
        "incidents": "SELECT * FROM incidents",
        "incident_filings": "SELECT * FROM incident_filings",
        "corrections_log": "SELECT * FROM corrections_log",
        "source_status": "SELECT * FROM source_status",
        "kev_vendor_advisories": "SELECT * FROM kev_vendor_advisories WHERE cve_id IN "
        "(SELECT cve_id FROM sample_kev) ORDER BY vendor_slug, kev_date_added DESC, cve_id",
    }
    tables = []
    for name, sql in queries.items():
        params = list(VENDORS) if "?" in sql else []
        snapshot = next(
            f["iceberg_snapshot_id"] for f in manifest["files"] if f["table"] == f"gold.{name}"
        )
        tables.append(ExportTable(name, con.execute(sql, params).to_arrow_table(), snapshot))
    sources = [
        Source(
            s["id"], s["description"], s["license"], s.get("attribution"), s.get("max_age_hours")
        )
        for s in manifest["sources"]
    ]
    generated_at = datetime.fromisoformat(manifest["generated_at"])
    objects = build_objects({t.name: t.table for t in tables})
    versions = publish(objects, [], suppressed=[], at=generated_at)
    export(tables, sources, out, generated_at=generated_at, stix=versions)


if __name__ == "__main__":
    make_sample(Path(sys.argv[1]), Path(sys.argv[2]))
