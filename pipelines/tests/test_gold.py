import hashlib
import json
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pyarrow as pa
import pytest
from ledger_pipelines.arrow import to_table
from ledger_pipelines.corrections import apply_corrections
from ledger_pipelines.export import ExportTable, Source, export, verify
from ledger_pipelines.gold import build_gold, gold_files
from ledger_pipelines.lakehouse import TABLES
from ledger_pipelines.stix import build_objects
from ledger_pipelines.stix_versions import bundle, publish
from ledger_schemas import (
    Advisory,
    BreachNotice,
    Correction,
    CrawlRun,
    CveCount,
    EntityLink,
    EpssScore,
    Incident,
    Organization,
    Product,
    Provenance,
    Relationship,
    ThirdPartyIncident,
    UnresolvedVendorName,
    Vendor,
    Vulnerability,
    make_id,
)
from pydantic import BaseModel

NOW = datetime(2026, 10, 24, tzinfo=UTC)


def prov(parser_id: str = "cisa-kev", confidence: int = 95) -> Provenance:
    return Provenance(
        source_url="https://www.cisa.gov/feed.json",
        raw_document_id="a" * 64,
        crawled_at=NOW,
        parser_id=parser_id,
        parser_version="0.1.0",
        confidence=confidence,
        license="CC0-1.0",
    )


def kev(cve: str, added: date, ransomware: str = "unknown") -> Vulnerability:
    return Vulnerability(
        cve_id=cve,
        description=f"{cve} from KEV",
        kev_date_added=added,
        kev_due_date=added,
        kev_ransomware_use=ransomware,  # type: ignore[arg-type]
        provenance=prov(),
    )


def silver() -> dict[str, Sequence[BaseModel]]:
    fortinet = Vendor(
        slug="fortinet",
        name="Fortinet",
        is_security_vendor=True,
        cpe_vendor="fortinet",
        provenance=prov("vendor-resolution", 90),
    )
    microsoft = Vendor(
        slug="microsoft",
        name="Microsoft",
        is_security_vendor=False,
        provenance=prov("vendor-resolution", 90),
    )
    fortios = Product(
        vendor_id=fortinet.id, slug="fortios", name="FortiOS", provenance=prov("vendor-resolution")
    )
    windows = Product(
        vendor_id=microsoft.id, slug="windows", name="Windows", provenance=prov("vendor-resolution")
    )
    vulns = [
        kev("CVE-2024-21762", date(2024, 2, 9), "known"),
        kev("CVE-2024-0001", date(2024, 2, 20)),
        kev("CVE-2024-0002", date(2024, 3, 1)),  # vendor unresolved: no relationship
        # An NVD-like row for the same CVE: gold merges it with the KEV row.
        Vulnerability(
            cve_id="CVE-2024-21762",
            description="NVD text",
            published=datetime(2024, 2, 8, tzinfo=UTC),
            cvss_v3_base_score=9.8,
            provenance=prov("nvd", 99),
        ),
    ]
    rels = [
        Relationship(
            relationship_type="has",
            source_ref=fortios.id,
            target_ref=make_id("vulnerability", "CVE-2024-21762"),
            provenance=prov("vendor-resolution"),
        ),
        Relationship(
            relationship_type="has",
            source_ref=windows.id,
            target_ref=make_id("vulnerability", "CVE-2024-0001"),
            provenance=prov("vendor-resolution"),
        ),
    ]
    return {
        "silver.vendors": [fortinet, microsoft],
        "silver.products": [fortios, windows],
        "silver.vulnerabilities": vulns,
        "silver.relationships": rels,
        "silver.product_mentions": [],
        "silver.organizations": [],
        "silver.incidents": [],
        "silver.third_party_incidents": [],
        "silver.epss_scores": [],
        "silver.breach_notices": [],
        "silver.advisories": [
            advisory(
                fortinet, "FG-IR-24-015", ["CVE-2024-21762"], datetime(2024, 2, 8, tzinfo=UTC)
            ),
            # A later bulletin covering the same CVE, and one that is only not affected.
            advisory(
                fortinet,
                "FG-IR-24-099",
                ["CVE-2024-21762", "CVE-2024-9999"],
                datetime(2024, 3, 1, tzinfo=UTC),
                not_affected=["CVE-2024-0002"],
            ),
        ],
        "silver.entity_links": [
            EntityLink(
                name_kind="cna",
                name="fortinet",
                target_type="vendor",
                target_id=fortinet.id,
                target_key="fortinet",
                rule="alias",
                provenance=prov("vendor-resolution", 95),
            ),
            EntityLink(name_kind="cna", name="mitre", provenance=prov("vendor-resolution", 0)),
        ],
        "silver.cve_counts": [
            cve_count("fortinet", "all", 1000),
            cve_count("fortinet", "kev", 30),
            # Microsoft has no cpe_vendor in these seeds, so its counts join to nothing.
            cve_count("microsoft", "all", 9000),
            cve_count("microsoft", "kev", 300),
        ],
    }


def advisory(
    vendor: Vendor,
    tracking_id: str,
    cves: list[str],
    released: datetime,
    *,
    not_affected: Sequence[str] = (),
) -> Advisory:
    return Advisory(
        vendor_id=vendor.id,
        vendor_slug=vendor.slug,
        tracking_id=tracking_id,
        title=f"Advisory {tracking_id}",
        status="final",
        version="1",
        initial_release=released,
        current_release=released,
        tlp="CLEAR",
        document_url=f"https://security.example.com/csaf/{tracking_id.lower()}.json",
        cve_ids=cves,
        not_affected_cve_ids=list(not_affected),
        cvss_base_score=9.8,
        cvss_version="3.1",
        cvss_severity="CRITICAL",
        provenance=prov("csaf", 90).model_copy(
            update={"source_url": f"https://security.example.com/csaf/{tracking_id.lower()}.json"}
        ),
    )


def cve_count(cpe_vendor: str, scope: str, count: int) -> CveCount:
    return CveCount(
        cpe_vendor=cpe_vendor,
        scope=scope,  # type: ignore[arg-type]
        cve_count=count,
        provenance=prov("nvd-cve-counts"),
    )


def tables(records: Mapping[str, Sequence[BaseModel]]) -> dict[str, pa.Table]:
    return {name: to_table(TABLES[name], rows) for name, rows in records.items()}


def inputs(corrections: Sequence[Correction] = ()) -> dict[str, pa.Table]:
    corrected = apply_corrections(tables(silver()), list(corrections))
    unresolved = [
        UnresolvedVendorName(vendor_name="Npm package", mentions=1, parser_ids=["cisa-kev"])
    ]
    return corrected | tables(
        {
            "ops.unresolved_vendor_names": unresolved,
            "ops.crawl_runs": [],
            "silver.corrections": list(corrections),
        }
    )


def test_gold_files_are_ordered_and_named() -> None:
    names = [name for name, _ in gold_files()]
    assert names[:2] == ["vulnerabilities", "kev_vendor_products"]
    assert len(names) == len(set(names))


def test_vulnerabilities_merge_sources() -> None:
    gold = build_gold(inputs())
    rows = {r["cve_id"]: r for r in gold["vulnerabilities"].to_pylist()}
    assert len(rows) == 3
    merged = rows["CVE-2024-21762"]
    assert merged["description"] == "NVD text"  # higher confidence wins
    assert merged["cvss_v3_base_score"] == 9.8
    assert merged["kev_date_added"] == date(2024, 2, 9)
    assert merged["days_to_kev"] == 1
    assert merged["sources"] == "cisa-kev;nvd"
    assert (
        merged["published"].tzinfo is not None
        and merged["published"].utcoffset().total_seconds() == 0
    )


def test_vendor_totals_and_monthly_share() -> None:
    gold = build_gold(inputs())
    vendors = {r["slug"]: r for r in gold["vendors"].to_pylist()}
    assert vendors["fortinet"]["kev_count"] == 1
    assert vendors["fortinet"]["kev_ransomware_known"] == 1
    monthly = {r["month"]: r for r in gold["security_vendor_kev_monthly"].to_pylist()}
    feb = monthly[date(2024, 2, 1)]
    assert (feb["kev_added"], feb["security_vendor_kev_added"]) == (2, 1)
    assert feb["security_vendor_share"] == 0.5
    # The unresolved CVE still counts toward the total.
    assert monthly[date(2024, 3, 1)]["kev_added"] == 1
    assert gold["unresolved_vendor_names"].to_pylist()[0]["vendor_name"] == "Npm package"


def correction(action: str, target: str, **kwargs: str) -> Correction:
    return Correction(
        request_ref="github#1",
        target_id=target,
        action=action,  # type: ignore[arg-type]
        reason="inaccurate",
        decided_at=NOW,
        **kwargs,
    )


def test_suppressing_a_vendor_removes_its_products_and_links() -> None:
    gold = build_gold(inputs([correction("suppress", make_id("identity", "fortinet"))]))
    assert "fortinet" not in {r["slug"] for r in gold["vendors"].to_pylist()}
    assert {r["vendor_slug"] for r in gold["kev_vendor_products"].to_pylist()} == {"microsoft"}
    # The CVE itself stays: only the vendor was suppressed.
    assert len(gold["vulnerabilities"]) == 3


def test_a_suppressed_vendor_is_revoked_in_stix() -> None:
    target = make_id("identity", "fortinet")
    first = publish(build_objects(build_gold(inputs())), [], suppressed=[], at=NOW)
    gold = build_gold(inputs([correction("suppress", target)]))
    later = NOW + timedelta(days=1)
    second = publish(build_objects(gold), first, suppressed=[target], at=later)
    assert "Fortinet" in bundle(first)
    assert "Fortinet" not in "".join(v.object for v in second)
    revoked = {v.object_id: json.loads(v.object) for v in second if v.revoked}
    assert revoked[target]["name"] == f"Withdrawn record {target.removeprefix('identity--')}"
    # Its product's links go with it; the vulnerability itself is still in the dataset.
    links = [o for o in revoked.values() if o["type"] == "relationship"]
    assert {o["relationship_type"] for o in links} == {"has", "related-to"}
    assert len(revoked) == 1 + len(links)
    assert target not in bundle(second)


def test_corrections_log_lists_decisions_without_amended_values() -> None:
    amend = correction(
        "amend",
        make_id("vulnerability", "CVE-2024-0001"),
        amend_field="kev_ransomware_use",
        amend_value='"known"',
    )
    (row,) = build_gold(inputs([amend]))["corrections_log"].to_pylist()
    assert (row["target_id"], row["action"], row["amend_field"]) == (
        amend.target_id,
        "amend",
        "kev_ransomware_use",
    )
    assert "amend_value" not in row


def filing(org: Organization, day: date, form: str, item: str, n: int) -> Incident:
    return Incident(
        organization_id=org.id,
        status="confirmed",
        disclosed_on=day,
        sec_accession=f"0000000001-26-{n:06d}",
        sec_form=form,  # type: ignore[arg-type]
        sec_item=item,  # type: ignore[arg-type]
        provenance=prov("sec-8k", 90 if item == "1.05" else 75),
    )


def test_incidents_group_a_companys_filings() -> None:
    org = Organization(sec_cik="0000000001", name="Example Corp", provenance=prov("sec-8k"))
    first = filing(org, date(2026, 1, 5), "8-K", "8.01", 1)
    filings = [
        first,
        filing(org, date(2026, 1, 20), "8-K", "1.05", 2),  # escalated: same incident
        filing(org, date(2026, 6, 1), "8-K/A", "1.05", 3),  # amendment: same incident
        filing(org, date(2026, 9, 1), "8-K", "8.01", 4),  # 224 days later: a new incident
    ]
    records = silver()
    records["silver.organizations"] = [org]
    records["silver.incidents"] = filings
    corrected = apply_corrections(tables(records), [])
    extra = tables(
        {"ops.unresolved_vendor_names": [], "ops.crawl_runs": [], "silver.corrections": []}
    )
    gold = build_gold(corrected | extra)
    incidents = gold["incidents"].to_pylist()
    assert [(i["first_disclosed_on"], i["filings"], i["material"]) for i in incidents] == [
        (date(2026, 9, 1), 1, False),
        (date(2026, 1, 5), 3, True),
    ]
    grouped = incidents[1]
    assert grouped["incident_id"] == first.id
    assert grouped["confidence"] == 90
    assert grouped["sec_accessions"].split(";")[0] == first.sec_accession
    assert gold["incident_filings"].num_rows == 4


def test_third_party_marks_reach_the_whole_incident() -> None:
    org = Organization(sec_cik="0000000001", name="Example Corp", provenance=prov("sec-8k"))
    first = filing(org, date(2026, 1, 5), "8-K", "8.01", 1)
    update = filing(org, date(2026, 1, 20), "8-K", "8.01", 2)
    other = filing(org, date(2026, 9, 1), "8-K", "8.01", 3)
    records = silver()
    records["silver.organizations"] = [org]
    records["silver.incidents"] = [first, update, other]
    records["silver.third_party_incidents"] = [
        ThirdPartyIncident(
            sec_accession=update.sec_accession,
            third_party="Example Processor",
            note="The vendor's incident exposed customer data.",
            provenance=prov("third-party-review", 90),
        )
    ]
    corrected = apply_corrections(tables(records), [])
    extra = tables(
        {"ops.unresolved_vendor_names": [], "ops.crawl_runs": [], "silver.corrections": []}
    )
    gold = build_gold(corrected | extra)
    filings = {f["sec_accession"]: f for f in gold["incident_filings"].to_pylist()}
    assert filings[update.sec_accession]["via_third_party"] is True
    assert filings[first.sec_accession]["via_third_party"] is False
    incidents = {i["incident_id"]: i for i in gold["incidents"].to_pylist()}
    marked, unmarked = incidents[first.id], incidents[other.id]
    assert (marked["via_third_party"], marked["third_party"]) == (True, "Example Processor")
    assert (unmarked["via_third_party"], unmarked["third_party"]) == (False, None)


def incident_gold(
    filings: Sequence[Incident], corrections: Sequence[Correction] = ()
) -> dict[str, pa.Table]:
    records = silver()
    records["silver.organizations"] = [
        Organization(sec_cik=cik, name=name, provenance=prov("sec-8k"))
        for cik, name in (("0000000001", "Example Corp"), ("0000000002", "Other Corp"))
    ]
    records["silver.incidents"] = filings
    corrected = apply_corrections(tables(records), list(corrections))
    extra = tables(
        {
            "ops.unresolved_vendor_names": [],
            "ops.crawl_runs": [],
            "silver.corrections": list(corrections),
        }
    )
    return build_gold(corrected | extra)


def filings_by_incident(gold: Mapping[str, pa.Table]) -> dict[str, int]:
    return {i["incident_id"]: i["filings"] for i in gold["incidents"].to_pylist()}


def grouped_filings() -> list[Incident]:
    """Three filings about one incident, a later incident, and another company's."""
    org = Organization(sec_cik="0000000001", name="Example Corp", provenance=prov("sec-8k"))
    other = Organization(sec_cik="0000000002", name="Other Corp", provenance=prov("sec-8k"))
    return [
        filing(org, date(2026, 1, 5), "8-K", "8.01", 1),
        filing(org, date(2026, 1, 20), "8-K", "1.05", 2),
        filing(org, date(2026, 3, 1), "8-K/A", "1.05", 3),
        filing(org, date(2026, 9, 1), "8-K", "8.01", 4),
        filing(other, date(2026, 1, 6), "8-K", "8.01", 5),
    ]


def test_suppressing_an_incident_removes_all_its_filings() -> None:
    """An incident's ID is its first filing's: the rest must not regroup under a new one."""
    filings = grouped_filings()
    first, _, _, later, other = filings
    before = incident_gold(filings)
    assert filings_by_incident(before) == {first.id: 3, later.id: 1, other.id: 1}
    fix = correction("suppress", first.id)
    after = incident_gold(filings, [fix])
    assert filings_by_incident(after) == {later.id: 1, other.id: 1}
    left = {f["filing_id"] for f in after["incident_filings"].to_pylist()}
    assert left == {later.id, other.id}
    # An amendment filed after the decision belongs to the removed incident too.
    org_id = first.organization_id
    amendment = first.model_copy(
        update={"sec_accession": "0000000001-26-000009", "disclosed_on": date(2026, 4, 1)}
    )
    amendment = Incident.model_validate(
        amendment.model_dump(exclude={"id"}) | {"sec_form": "8-K/A", "organization_id": org_id}
    )
    assert filings_by_incident(incident_gold([*filings, amendment], [fix])) == {
        later.id: 1,
        other.id: 1,
    }

    # The feed withdraws the incident and publishes no replacement.
    published = publish(build_objects(before), [], suppressed=[], at=NOW)
    versions = publish(
        build_objects(after), published, suppressed=[first.id], at=NOW + timedelta(days=1)
    )
    live = {v.object_id for v in versions if not v.revoked and v.object_id.startswith("incident--")}
    assert live == {later.id, other.id}
    assert first.id in {v.object_id for v in versions if v.revoked}


def test_suppressing_a_later_filing_keeps_its_incident() -> None:
    filings = grouped_filings()
    first, second = filings[:2]
    gold = incident_gold(filings, [correction("suppress", second.id)])
    assert filings_by_incident(gold)[first.id] == 2
    assert second.id not in {f["filing_id"] for f in gold["incident_filings"].to_pylist()}


def test_suppressions_follow_the_incidents_published_when_decided() -> None:
    """Removing the middle filing splits a chain; the new incident's ID then removes all of it."""
    org = Organization(sec_cik="0000000001", name="Example Corp", provenance=prov("sec-8k"))
    days = (date(2026, 1, 1), date(2026, 3, 15), date(2026, 5, 25), date(2026, 6, 10))
    a, b, c, d = (filing(org, day, "8-K", "8.01", n) for n, day in enumerate(days, start=1))
    assert filings_by_incident(incident_gold([a, b, c, d])) == {a.id: 4}
    drop_b = correction("suppress", b.id)
    assert filings_by_incident(incident_gold([a, b, c, d], [drop_b])) == {a.id: 1, c.id: 2}
    drop_c = correction("suppress", c.id).model_copy(update={"decided_at": NOW + timedelta(days=1)})
    # File order doesn't matter, only when each was decided.
    assert filings_by_incident(incident_gold([a, b, c, d], [drop_c, drop_b])) == {a.id: 1}


def dispute(target: str, note: str, ref: str = "github#1") -> Correction:
    return Correction(
        request_ref=ref,
        target_id=target,
        action="dispute",
        reason="disputed",
        decided_at=NOW,
        public_note=note,
    )


def test_a_disputed_incident_stays_published_and_marked() -> None:
    filings = grouped_filings()
    first, second, _, later, _ = filings
    before = incident_gold(filings)
    note = "The company says no customer data was involved."
    # Contesting the incident, or any filing in it, marks the whole incident.
    for target in (first, second):
        gold = incident_gold(filings, [dispute(target.id, note)])
        assert filings_by_incident(gold) == filings_by_incident(before)
        rows = {i["incident_id"]: i for i in gold["incidents"].to_pylist()}
        assert (rows[first.id]["disputed"], rows[first.id]["dispute_note"]) == (True, note)
        assert (rows[later.id]["disputed"], rows[later.id]["dispute_note"]) == (False, None)
        marked = {f["incident_id"] for f in gold["incident_filings"].to_pylist() if f["disputed"]}
        assert marked == {first.id}

    objects = {o["id"]: o for o in build_objects(gold)}
    assert objects[first.id]["labels"] == ["disputed"]
    assert note in json.dumps(objects[first.id]["extensions"])
    assert "labels" not in objects[later.id]
    assert "disputed" not in json.dumps(objects[later.id])

    # In the feed the marked object is one new version, and so is lifting the dispute.
    day = timedelta(days=1)
    v1 = publish(build_objects(before), [], suppressed=[], at=NOW)
    v2 = publish(build_objects(gold), v1, suppressed=[], at=NOW + day)
    assert {v.object_id for v in v2} - {v.object_id for v in v2 if v in v1} == {first.id}
    v3 = publish(build_objects(before), v2, suppressed=[], at=NOW + 2 * day)
    (lifted,) = [v for v in v3 if v.object_id == first.id]
    assert not lifted.revoked and "disputed" not in lifted.object


def test_two_disputes_keep_both_notes_and_a_removal_wins() -> None:
    filings = grouped_filings()
    first, second = filings[:2]
    both = [dispute(first.id, "First."), dispute(second.id, "Second.", "github#2")]
    (row,) = [i for i in incident_gold(filings, both)["incidents"].to_pylist() if i["disputed"]]
    assert row["dispute_note"] == "First. Second."
    removed = incident_gold(filings, [*both, correction("suppress", first.id)])
    assert first.id not in filings_by_incident(removed)
    assert not any(i["disputed"] for i in removed["incidents"].to_pylist())


def test_a_disputed_cve_is_marked_wherever_it_appears() -> None:
    note = "The vendor says this product is not affected."
    gold = build_gold(inputs([dispute(make_id("vulnerability", "CVE-2024-21762"), note)]))
    for table in ("vulnerabilities", "kev_vendor_products"):
        marked = {r["cve_id"]: r["dispute_note"] for r in gold[table].to_pylist() if r["disputed"]}
        assert marked == {"CVE-2024-21762": note}
        assert any(not r["disputed"] for r in gold[table].to_pylist())
    objects = {o.get("name"): o for o in build_objects(gold)}
    assert objects["CVE-2024-21762"]["labels"] == ["disputed"]
    assert "labels" not in objects["CVE-2024-0001"]


def test_suppressing_an_organization_removes_its_incidents() -> None:
    org = Organization(sec_cik="0000885725", name="Example Corp", provenance=prov("sec-8k"))
    incident = Incident(
        organization_id=org.id,
        status="confirmed",
        disclosed_on=date(2026, 9, 8),
        sec_accession="0000885725-26-000059",
        sec_form="8-K",
        sec_item="1.05",
        provenance=prov("sec-8k"),
    )
    silver = tables({"silver.organizations": [org], "silver.incidents": [incident]})
    corrected = apply_corrections(silver, [correction("suppress", org.id)])
    assert corrected["silver.organizations"].num_rows == 0
    assert corrected["silver.incidents"].num_rows == 0


def test_suppressing_a_vulnerability_removes_every_row_about_it() -> None:
    target = make_id("vulnerability", "CVE-2024-21762")
    gold = build_gold(inputs([correction("suppress", target)]))
    assert "CVE-2024-21762" not in {r["cve_id"] for r in gold["vulnerabilities"].to_pylist()}
    assert "CVE-2024-21762" not in {r["cve_id"] for r in gold["kev_vendor_products"].to_pylist()}


def test_amend_changes_a_field_everywhere() -> None:
    target = make_id("vulnerability", "CVE-2024-0001")
    amend = correction("amend", target, amend_field="kev_ransomware_use", amend_value='"known"')
    gold = build_gold(inputs([amend]))
    row = next(r for r in gold["vulnerabilities"].to_pylist() if r["cve_id"] == "CVE-2024-0001")
    assert row["kev_ransomware_use"] == "known"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [("cve_id", '"CVE-2024-9999"', "natural key"), ("no_such_field", "1", "no field")],
)
def test_amend_cannot_break_keys_or_schema(field: str, value: str, message: str) -> None:
    target = make_id("vulnerability", "CVE-2024-0001")
    with pytest.raises(ValueError, match=message):
        inputs([correction("amend", target, amend_field=field, amend_value=value)])


def test_export_writes_files_and_a_verifiable_manifest(tmp_path: Path) -> None:
    gold = build_gold(inputs())
    items = [ExportTable(name, table, snapshot_id=7) for name, table in gold.items()]
    sources = [Source("cisa-kev", "CISA KEV", "CC0-1.0")]
    stix = publish(build_objects(gold), [], suppressed=[], at=NOW)
    manifest = export(items, sources, tmp_path, generated_at=NOW, stix=stix)
    assert {f["format"] for f in manifest["files"]} == {"parquet", "csv", "json", "stix"}
    assert len(manifest["files"]) == 3 * len(gold) + 2
    (entry,) = (f for f in manifest["files"] if f["format"] == "stix")
    assert (entry["path"], entry["table"]) == ("stix-bundle.json", "stix.bundle")
    assert entry["rows"] == len(json.loads((tmp_path / entry["path"]).read_text())["objects"])
    on_disk = json.loads((tmp_path / "datasets.json").read_text())
    assert on_disk == manifest and on_disk["license"] == "CC-BY-4.0"
    vulns = json.loads((tmp_path / "vulnerabilities.json").read_text())
    assert {v["cve_id"] for v in vulns} >= {"CVE-2024-21762"}
    assert verify(tmp_path) == []

    (tmp_path / "vendors.csv").write_text("tampered\n")
    (tmp_path / "vendors.json").unlink()
    assert sorted(verify(tmp_path)) == ["vendors.csv: checksum mismatch", "vendors.json: missing"]


def test_security_vendor_summary() -> None:
    gold = build_gold(inputs())
    rows = {r["vendor_group"]: r for r in gold["security_vendor_summary"].to_pylist()}
    security, others = rows["security_vendors"], rows["all_other_vendors"]
    assert (security["kev_count"], security["ransomware_known"]) == (1, 1)
    assert security["ransomware_share"] == 1.0
    # Only the NVD-merged CVE has a publication date, so only it counts toward time to KEV.
    assert (security["recent_cves"], security["median_days_to_kev"]) == (1, 1.0)
    assert security["share_within_7_days"] == 1.0
    # Unresolved CVEs count as "other": they are not known to be security vendors'.
    assert (others["kev_count"], others["recent_cves"]) == (2, 0)
    assert others["median_days_to_kev"] is None


def test_vendor_cve_counts() -> None:
    (row,) = build_gold(inputs())["vendor_cve_counts"].to_pylist()
    assert (row["slug"], row["nvd_cve_count"], row["nvd_kev_count"]) == ("fortinet", 1000, 30)
    assert row["kev_share"] == 0.03
    assert row["counted_at"] == NOW


def test_vendor_cve_counts_need_both_scopes() -> None:
    records = silver()
    records["silver.cve_counts"] = [cve_count("fortinet", "all", 1000)]
    corrected = apply_corrections(tables(records), [])
    unresolved = tables(
        {"ops.unresolved_vendor_names": [], "ops.crawl_runs": [], "silver.corrections": []}
    )
    assert build_gold(corrected | unresolved)["vendor_cve_counts"].num_rows == 0


# Aggregates name their `sources`; the corrections log records maintainer decisions and
# the source status our own runs, not facts.
AGGREGATES = {
    "security_vendor_kev_monthly",
    "security_vendor_summary",
    "unresolved_vendor_names",
    "vendor_signals",
    "security_vendor_signals",
    "breach_notice_yearly",
    "breach_notice_groups",
    "entity_resolution_summary",
    "breach_notifier_summary",
}
NOT_FACTS = {"corrections_log", "source_status"}
# What every row of a row-level table must carry, and the column names that hold it (plural
# where a row merges several source documents).
PROVENANCE = {
    "source": ("source_url", "source_urls"),
    "crawl time": ("crawled_at", "counted_at"),
    "confidence": ("confidence",),
    "license": ("license", "licenses"),
}


def test_every_published_fact_carries_provenance() -> None:
    org = Organization(sec_cik="0000000001", name="Example Corp", provenance=prov("sec-8k"))
    records = silver()
    records["silver.organizations"] = [org]
    records["silver.incidents"] = [filing(org, date(2026, 1, 5), "8-K", "8.01", 1)]
    corrected = apply_corrections(tables(records), [])
    extra = tables(
        {"ops.unresolved_vendor_names": [], "ops.crawl_runs": [], "silver.corrections": []}
    )
    gold = build_gold(corrected | extra)
    assert set(gold) == {name for name, _ in gold_files()}
    for name, table in gold.items():
        if name in NOT_FACTS:
            continue
        if name in AGGREGATES:
            assert "sources" in table.column_names, f"gold.{name} doesn't name its sources"
            continue
        assert table.num_rows > 0, f"the fixture has no rows for gold.{name}"
        for what, columns in PROVENANCE.items():
            present = [c for c in columns if c in table.column_names]
            assert present, f"gold.{name} has no {what} column ({' or '.join(columns)})"
            values = table.column(present[0]).to_pylist()
            assert None not in values, f"gold.{name}.{present[0]} has empty values"


def signal_inputs() -> dict[str, pa.Table]:
    """The base fixture plus what the CVE List, NVD's own score, and EPSS add."""
    records = silver()
    cve_list = prov("cve-list", 96)
    records["silver.vulnerabilities"] = [
        *records["silver.vulnerabilities"],
        # Fortinet's CVE: the CNA scored it 9.6, NVD 9.8; automatable with total impact.
        Vulnerability(
            cve_id="CVE-2024-21762",
            published=datetime(2024, 2, 9, 8, tzinfo=UTC),
            cvss_v3_base_score=9.6,
            cvss_v3_scorer="cna",
            cve_assigner="fortinet",
            cve_reserved=datetime(2024, 1, 2, tzinfo=UTC),
            ssvc_exploitation="active",
            ssvc_automatable="yes",
            ssvc_technical_impact="total",
            provenance=cve_list,
        ),
        Vulnerability(
            cve_id="CVE-2024-21762",
            cvss_v3_base_score=9.8,
            cvss_v3_scorer="nvd",
            provenance=prov("nvd", 97),
        ),
        # Microsoft's: not automatable, and only a third party's score.
        Vulnerability(
            cve_id="CVE-2024-0001",
            cvss_v3_base_score=7.8,
            cvss_v3_scorer="other",
            cve_assigner="microsoft",
            ssvc_automatable="no",
            ssvc_technical_impact="total",
            provenance=cve_list,
        ),
    ]
    records["silver.epss_scores"] = [
        # Listed 2024-02-20, scored the day before. CVE-2024-21762 (listed 2024-02-09) has a
        # score only for another day, so it counts as unscored before its listing.
        epss("CVE-2024-0001", date(2024, 2, 19), 0.02),
        epss("CVE-2024-21762", date(2024, 2, 20), 0.9),
    ]
    corrected = apply_corrections(tables(records), [])
    return corrected | tables(
        {"ops.unresolved_vendor_names": [], "ops.crawl_runs": [], "silver.corrections": []}
    )


def epss(cve: str, day: date, score: float) -> EpssScore:
    return EpssScore(
        vulnerability_id=make_id("vulnerability", cve),
        cve_id=cve,
        score_date=day,
        epss=score,
        percentile=score,
        provenance=prov("epss").model_copy(
            update={"source_url": "https://api.first.org/epss", "license": "LicenseRef-EPSS"}
        ),
    )


def test_vulnerabilities_carry_cna_ssvc_and_epss() -> None:
    rows = {r["cve_id"]: r for r in build_gold(signal_inputs())["vulnerabilities"].to_pylist()}
    forti = rows["CVE-2024-21762"]
    assert forti["cve_assigner"] == "fortinet"
    assert forti["days_reserved_before_published"] == 37
    assert (forti["nvd_cvss_v3_base_score"], forti["cna_cvss_v3_base_score"]) == (9.8, 9.6)
    assert forti["cvss_v3_base_score"] == 9.8  # the headline score is still the most confident
    assert (forti["ssvc_automatable"], forti["ssvc_technical_impact"]) == ("yes", "total")
    assert forti["epss_before_kev"] is None  # its only score is for another day
    assert forti["sources"] == "cisa-kev;cve-list;nvd"
    ms = rows["CVE-2024-0001"]
    assert (ms["epss_before_kev"], ms["epss_score_date"]) == (0.02, date(2024, 2, 19))
    # A third party's score is neither NVD's nor the CNA's.
    assert ms["nvd_cvss_v3_base_score"] is None and ms["cna_cvss_v3_base_score"] is None
    # The EPSS document joins the row's provenance.
    assert ms["sources"] == "cisa-kev;cve-list;epss"
    assert "https://api.first.org/epss" in ms["source_urls"].split(";")
    assert ms["licenses"] == "CC0-1.0;LicenseRef-EPSS"
    # Nothing known about the third CVE beyond KEV.
    assert rows["CVE-2024-0002"]["ssvc_automatable"] is None


def test_vendor_signals_count_each_signal() -> None:
    gold = build_gold(signal_inputs())
    vendors = {r["slug"]: r for r in gold["vendor_signals"].to_pylist()}
    forti = vendors["fortinet"]
    assert (forti["kev_count"], forti["ssvc_assessed"], forti["automatable_total"]) == (1, 1, 1)
    assert (forti["cvss_both_scored"], forti["cna_scored_lower"]) == (1, 1)
    assert (forti["epss_asked"], forti["epss_scored"], forti["epss_unscored"]) == (1, 0, 1)
    assert forti["median_days_reserved_before_published"] == 37
    ms = vendors["microsoft"]
    assert (ms["automatable"], ms["total_impact"], ms["automatable_total"]) == (0, 1, 0)
    assert (ms["epss_scored"], ms["epss_under_10pct"], ms["median_epss_before_kev"]) == (1, 1, 0.02)
    groups = {r["vendor_group"]: r for r in gold["security_vendor_signals"].to_pylist()}
    security, others = groups["security_vendors"], groups["all_other_vendors"]
    assert (security["kev_count"], others["kev_count"]) == (1, 2)
    assert security["automatable_total_share"] == 1.0
    assert security["cna_scored_lower_share"] == 1.0
    # The unresolved CVE was listed after the last day EPSS was asked about: not counted.
    assert (others["epss_asked"], others["epss_scored"], others["epss_unscored"]) == (1, 1, 0)
    assert others["epss_under_10pct_share"] == 1.0


def test_signals_are_empty_not_wrong_before_the_new_sources_run() -> None:
    gold = build_gold(inputs())
    (forti,) = [r for r in gold["vendor_signals"].to_pylist() if r["slug"] == "fortinet"]
    assert (forti["ssvc_assessed"], forti["epss_asked"], forti["epss_unscored"]) == (0, 0, 0)
    for group in gold["security_vendor_signals"].to_pylist():
        assert group["automatable_total_share"] is None
        assert group["epss_unscored_share"] is None


def notice(
    notice_id: int,
    submitted: date,
    *,
    aware: date | None = None,
    started: date | None = None,
    cause: str = "cyberattack",
    attack_type: str | None = "ransomware",
    industry: str = "Health",
    residents: int | None = 1000,
) -> BreachNotice:
    return BreachNotice(
        jurisdiction="US-WA",
        notice_id=str(notice_id),
        organization_name=f"Example {notice_id}",
        status="confirmed",
        submitted_on=submitted,
        aware_on=aware,
        breach_started_on=started,
        cause=cause,  # type: ignore[arg-type]
        attack_type=attack_type,  # type: ignore[arg-type]
        industry=industry,
        residents_affected=residents,
        provenance=prov("wa-breach-notices", 90),
    )


def breach_gold(corrections: Sequence[Correction] = ()) -> dict[str, pa.Table]:
    records = silver()
    records["silver.breach_notices"] = [
        notice(1, date(2024, 3, 1), aware=date(2024, 2, 20), started=date(2024, 2, 10)),
        notice(2, date(2024, 6, 1), aware=date(2024, 3, 3), started=date(2024, 3, 1)),
        notice(3, date(2024, 7, 1), cause="theft-or-mistake", attack_type=None, industry="Finance"),
        # Dates out of order: counted as a notice, left out of the day counts.
        notice(4, date(2025, 1, 10), aware=date(2025, 1, 1), started=date(2025, 1, 5)),
    ]
    org = Organization(sec_cik="0000000001", name="Filer Corp", provenance=prov("sec-8k"))
    records["silver.organizations"] = [org]
    records["silver.incidents"] = [filing(org, date(2026, 1, 5), "8-K", "1.05", 1)]
    records["silver.entity_links"] = [
        *records["silver.entity_links"],
        # Notices 1 and 2 are the same organization, which also files with the SEC.
        *(notifier(name, "example1", org.id) for name in ("Example 1", "Example 2")),
        notifier("Example 3", "example3"),
        notifier("Example 4", "example4"),
    ]
    corrected = apply_corrections(tables(records), list(corrections))
    extra = tables(
        {
            "ops.unresolved_vendor_names": [],
            "ops.crawl_runs": [],
            "silver.corrections": list(corrections),
        }
    )
    return build_gold(corrected | extra)


def notifier(name: str, core: str, org_id: str | None = None) -> EntityLink:
    return EntityLink(
        name_kind="breach-notice",
        name=name,
        target_type="org" if org_id else None,
        target_id=org_id,
        target_key="0000000001" if org_id else None,
        rule="core" if org_id else None,
        group_id=hashlib.sha256(core.encode()).hexdigest(),
        provenance=prov("vendor-resolution", 80 if org_id else 0),
    )


def test_breach_notices_per_year() -> None:
    years = {r["year"]: r for r in breach_gold()["breach_notice_yearly"].to_pylist()}
    y2024 = years[2024]
    assert (y2024["notices"], y2024["cyberattacks"], y2024["ransomware"]) == (3, 2, 2)
    assert y2024["ransomware_share"] == 0.6667
    assert (y2024["discover_measured"], y2024["median_days_to_discover"]) == (2, 6.0)
    assert (y2024["notify_measured"], y2024["median_days_to_notify"]) == (2, 50.0)
    assert y2024["share_notified_after_30_days"] == 0.5
    assert y2024["residents_affected"] == 3000
    y2025 = years[2025]
    assert (y2025["notices"], y2025["discover_measured"], y2025["notify_measured"]) == (1, 0, 1)
    assert y2025["median_days_to_discover"] is None


def test_breach_notice_groups_and_no_names_in_gold() -> None:
    gold = breach_gold()
    groups = {(r["dimension"], r["label"]): r for r in gold["breach_notice_groups"].to_pylist()}
    assert groups[("industry", "Health")]["notices"] == 3
    assert groups[("cause", "theft-or-mistake")]["ransomware"] == 0
    # Attack types are counted for cyberattacks only.
    assert groups[("attack_type", "ransomware")]["notices"] == 3
    assert ("attack_type", "not-stated") not in groups
    # Only aggregates are published from this source: no gold table carries a notifier's name.
    for name, table in gold.items():
        for column in table.column_names:
            values = table.column(column).to_pylist()
            assert not any(isinstance(v, str) and v.startswith("Example ") for v in values), (
                f"gold.{name}.{column} names a notifying organization"
            )
    objects = build_objects(gold)
    assert "Example " not in json.dumps(objects)
    assert [o["type"] for o in objects].count("incident") == 1  # the SEC filing only


def test_suppressing_a_breach_notice_removes_it_from_the_counts() -> None:
    target = make_id("incident", "breach-notice", "us-wa", "3")
    years = {
        r["year"]: r
        for r in breach_gold([correction("suppress", target)])["breach_notice_yearly"].to_pylist()
    }
    assert years[2024]["notices"] == 2


def test_entity_links_and_resolution_summary() -> None:
    gold = build_gold(inputs())
    links = {r["name"]: r for r in gold["entity_links"].to_pylist()}
    assert links["fortinet"]["linked"] and links["fortinet"]["target_name"] == "Fortinet"
    assert links["fortinet"]["is_security_vendor"] is True
    assert not links["mitre"]["linked"] and links["mitre"]["confidence"] == 0
    summary = {r["name_kind"]: r for r in gold["entity_resolution_summary"].to_pylist()}
    cna = summary["cna"]
    assert (cna["names"], cna["resolved"], cna["unresolved"], cna["distinct_entities"]) == (
        2,
        1,
        1,
        1,
    )
    assert cna["by_alias"] == 1
    assert summary["kev"]["unresolved"] == 1  # "Npm package" in the fixture


def test_suppressing_a_vendor_removes_links_to_it() -> None:
    gold = build_gold(inputs([correction("suppress", make_id("identity", "fortinet"))]))
    assert "fortinet" not in {r["name"] for r in gold["entity_links"].to_pylist()}


def test_breach_notifier_summary_counts_without_names() -> None:
    gold = breach_gold()
    (row,) = gold["breach_notifier_summary"].to_pylist()
    assert (row["notices"], row["notifiers"], row["repeat_notifiers"]) == (4, 3, 1)
    assert (row["notices_from_repeat_notifiers"], row["most_notices_by_one_notifier"]) == (2, 2)
    assert row["notifiers_that_file_with_sec"] == 1
    assert row["sec_incident_companies_with_a_notice"] == 1
    assert row["notices_name_withheld"] == 0
    # Notifier names are resolved in silver but never listed in gold.
    assert "breach-notice" not in {r["name_kind"] for r in gold["entity_links"].to_pylist()}
    kinds = {r["name_kind"]: r for r in gold["entity_resolution_summary"].to_pylist()}
    assert (kinds["breach-notice"]["names"], kinds["breach-notice"]["resolved"]) == (4, 2)


def test_advisories_publish_facts_and_a_link() -> None:
    rows = {r["tracking_id"]: r for r in build_gold(inputs())["advisories"].to_pylist()}
    later = rows["FG-IR-24-099"]
    assert (later["vendor_slug"], later["cves"], later["cve_ids"]) == (
        "fortinet",
        2,
        "CVE-2024-21762;CVE-2024-9999",
    )
    assert later["not_affected_cve_ids"] == "CVE-2024-0002"
    assert later["document_url"] == "https://security.example.com/csaf/fg-ir-24-099.json"
    assert later["is_security_vendor"] is True


def test_kev_entries_get_the_earliest_covering_advisory() -> None:
    rows = build_gold(inputs())["kev_vendor_advisories"].to_pylist()
    # Only vendors that publish CSAF: Fortinet here, not Microsoft.
    assert {r["vendor_slug"] for r in rows} == {"fortinet"}
    (forti,) = rows
    assert (forti["cve_id"], forti["advisory_tracking_id"]) == ("CVE-2024-21762", "FG-IR-24-015")
    assert forti["days_advisory_before_kev"] == 1  # advisory 2024-02-08, KEV 2024-02-09
    assert forti["licenses"] == "CC0-1.0;CC0-1.0"


def test_a_kev_entry_no_advisory_covers_has_none() -> None:
    records = silver()
    fortinet = Vendor(
        slug="fortinet",
        name="Fortinet",
        is_security_vendor=True,
        provenance=prov("vendor-resolution", 90),
    )
    records["silver.advisories"] = [
        advisory(fortinet, "FG-IR-24-100", ["CVE-2024-7777"], datetime(2024, 1, 1, tzinfo=UTC))
    ]
    extra = tables(
        {"ops.unresolved_vendor_names": [], "ops.crawl_runs": [], "silver.corrections": []}
    )
    (row,) = build_gold(apply_corrections(tables(records), []) | extra)[
        "kev_vendor_advisories"
    ].to_pylist()
    assert (row["advisory_tracking_id"], row["days_advisory_before_kev"]) == (None, None)
    assert row["source_urls"] == "https://www.cisa.gov/feed.json"


def test_suppressing_an_advisory_or_its_vendor_removes_it() -> None:
    first = make_id("x-ledger-advisory", "fortinet", "FG-IR-24-015")
    gold = build_gold(inputs([correction("suppress", first)]))
    assert [r["tracking_id"] for r in gold["advisories"].to_pylist()] == ["FG-IR-24-099"]
    (row,) = gold["kev_vendor_advisories"].to_pylist()
    assert row["advisory_tracking_id"] == "FG-IR-24-099"
    gold = build_gold(inputs([correction("suppress", make_id("identity", "fortinet"))]))
    assert gold["advisories"].num_rows == 0
    assert gold["kev_vendor_advisories"].num_rows == 0


def crawl_run(
    kind: str, day: int, status: str = "succeeded", *, n: int = 22, source: str = "sec-8k"
) -> CrawlRun:
    at = datetime(2026, 12, day, 4, 40 if kind == "crawl" else 43, tzinfo=UTC)
    return CrawlRun(
        run_id=f"{kind}:{source}:{day}",
        kind=kind,  # type: ignore[arg-type]
        source_id=source,
        plugin_version="0.1.0",
        started_at=at,
        finished_at=at,
        status=status,  # type: ignore[arg-type]
        documents=n,
        records=0 if kind == "crawl" else n,
    )


def source_status(*runs: CrawlRun) -> dict[str, dict[str, object]]:
    gold = build_gold(inputs() | tables({"ops.crawl_runs": runs}))
    return {r["source_id"]: r for r in gold["source_status"].to_pylist()}


def test_source_status_through_a_failure_and_recovery() -> None:
    """2026-12-25: EDGAR answered 500 after 15 of 22 searches, and recovered the next day."""
    good = [crawl_run("crawl", 24), crawl_run("parse", 24, n=238)]
    # The documents fetched before the failure don't make it a good crawl.
    failed = crawl_run("crawl", 25, "failed", n=15)
    row = source_status(*good, failed)["sec-8k"]
    assert (row["last_crawl_at"], row["last_crawl_status"]) == (failed.started_at, "failed")
    assert row["last_good_crawl_at"] == good[0].started_at
    assert (row["last_good_parse_at"], row["records"]) == (good[1].started_at, 238)

    recovered = [crawl_run("crawl", 26), crawl_run("parse", 26, n=240)]
    row = source_status(*good, failed, *recovered)["sec-8k"]
    assert row["last_crawl_status"] == "succeeded"
    assert row["last_good_crawl_at"] == row["last_crawl_at"] == recovered[0].started_at
    assert row["records"] == 240


def test_source_status_of_sources_without_good_data() -> None:
    rows = source_status(
        crawl_run("crawl", 25, "failed", n=0, source="never"),
        crawl_run("crawl", 24, source="empty"),
        crawl_run("crawl", 25, n=0, source="empty"),
        crawl_run("crawl", 25, "partial", source="partial"),
        crawl_run("parse", 24, n=9, source="partial"),
        crawl_run("parse", 25, "failed", n=0, source="partial"),
        crawl_run("export", 25, source="export"),
    )
    assert set(rows) == {"never", "empty", "partial"}  # only sources, not pipeline steps
    assert rows["never"]["last_good_crawl_at"] is None and rows["never"]["records"] is None
    assert rows["empty"]["last_crawl_status"] == "empty"
    assert rows["empty"]["last_good_crawl_at"] == datetime(2026, 12, 24, 4, 40, tzinfo=UTC)
    partial = rows["partial"]
    assert partial["last_good_crawl_at"] == partial["last_crawl_at"]
    # A download that can't be parsed leaves the older records in place.
    assert (partial["last_parse_status"], partial["records"]) == ("failed", 9)
