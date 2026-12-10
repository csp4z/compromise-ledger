import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from ledger_crawl import FetchedDocument, ParseContext, ReductionError
from ledger_crawl.registry import discover_crawlers, discover_parsers
from ledger_crawl.testing import FIXED_NOW, Fixture, offline_context
from ledger_crawler_csaf import CSAF_FACTS, CsafCrawler, CsafParser, reduce_csaf
from ledger_crawler_csaf.crawler import (
    MAX_FAILURES,
    UnsupportedDistributionError,
    changed_documents,
    directory_urls,
)
from ledger_crawler_csaf.parser import CSAF_CONFIDENCE
from ledger_schemas import Advisory, RawDocument, make_id

FIXTURES = Path(__file__).parents[1] / "fixtures"
METADATA_URL = "https://security.paloaltonetworks.com/.well-known/csaf/provider-metadata.json"
DIRECTORY = "https://security.paloaltonetworks.com/.well-known/csaf/"
CHANGES_URL = f"{DIRECTORY}changes.csv"
PLACEHOLDER = "Placeholder advisory prose that must never be stored."


def csaf_document(tracking_id: str, *cves: str, released: str = "2024-04-12T06:55:00Z") -> bytes:
    """A synthetic CSAF document with the shape of a vendor's, prose included. Real advisories
    are not committed: their text is the vendor's copyright (ADR 0009)."""
    return json.dumps(
        {
            "document": {
                "category": "csaf_vex",
                "csaf_version": "2.0",
                "title": f"Example advisory {tracking_id}",
                "notes": [{"category": "description", "text": PLACEHOLDER}],
                "publisher": {
                    "category": "vendor",
                    "name": "Example Vendor",
                    "namespace": "https://security.example.com",
                    "contact_details": "psirt@example.com",
                },
                "distribution": {
                    "text": "Copyright Example Vendor. All rights reserved.",
                    "tlp": {"label": "CLEAR", "url": "https://www.first.org/tlp/"},
                },
                "tracking": {
                    "id": tracking_id,
                    "status": "final",
                    "version": "2",
                    "initial_release_date": released,
                    "current_release_date": "2024-05-01T00:00:00Z",
                    "revision_history": [{"number": "1", "summary": PLACEHOLDER}],
                },
            },
            "product_tree": {"branches": [{"name": "Example OS", "category": "product_name"}]},
            "vulnerabilities": [
                {
                    "cve": cve,
                    "cwe": {"id": "CWE-77", "name": "Command injection"},
                    "notes": [{"category": "summary", "text": PLACEHOLDER}],
                    "product_status": {"known_affected": ["p1", "p2"], "fixed": ["p3"]},
                    "remediations": [{"category": "vendor_fix", "details": PLACEHOLDER}],
                    "threats": [{"category": "exploit_status", "details": PLACEHOLDER}],
                    "scores": [
                        {
                            "products": ["p1"],
                            "cvss_v3": {
                                "version": "3.1",
                                "baseScore": 10.0,
                                "baseSeverity": "CRITICAL",
                                "vectorString": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:C/C:H/I:H/A:H",
                                "attackVector": "NETWORK",
                            },
                        }
                    ],
                }
                for cve in cves
            ],
        }
    ).encode()


def listing(*rows: tuple[str, str]) -> bytes:
    return "".join(f'"{path}","{when}"\n' for path, when in rows).encode()


def routes(changes: bytes, documents: dict[str, bytes]) -> dict[str, Fixture]:
    served = {
        METADATA_URL: Fixture(FIXTURES / "provider-metadata.json"),
        CHANGES_URL: Fixture(changes, content_type="text/csv"),
    }
    return served | {f"{DIRECTORY}{p}": Fixture(body) for p, body in documents.items()}


def crawl(
    served: dict[str, Fixture],
    *,
    seen: frozenset[str] = frozenset(),
    last_success: datetime | None = None,
) -> tuple[list[FetchedDocument], list[str]]:
    crawler = CsafCrawler()
    with offline_context(crawler.meta, served, seen_urls=seen, last_success=last_success) as ctx:
        return list(crawler.fetch(ctx)), ctx.skipped


def reduced_raw(path: str, body: bytes) -> RawDocument:
    return RawDocument(
        id=hashlib.sha256(body).hexdigest(),
        source_id="csaf",
        crawler_version="0.1.0",
        url=f"{DIRECTORY}{path}",
        fetched_at=FIXED_NOW,
        http_status=200,
        content_type="application/json",
        size_bytes=len(body),
        reduced_by=CSAF_FACTS.id,
    )


def parse(path: str, body: bytes) -> list[Advisory]:
    raw = reduced_raw(path, body)
    ctx = ParseContext(CsafParser.meta, raw, CsafCrawler.meta.license)
    return list(CsafParser().parse(body, ctx))


def fixture_advisory(name: str) -> Advisory:
    year = "2026" if name.startswith("pan-sa") else name.split("-")[1]
    (advisory,) = parse(f"{year}/{name}.json", (FIXTURES / "reduced" / f"{name}.json").read_bytes())
    return advisory


# Reduction ------------------------------------------------------------------------------------


def test_reduction_keeps_facts_and_drops_every_piece_of_text() -> None:
    reduced = reduce_csaf(csaf_document("EX-2024-0001", "CVE-2024-3400"))
    assert PLACEHOLDER.encode() not in reduced
    for dropped in (b"Copyright", b"psirt@example.com", b"Example OS", b"attackVector", b"Command"):
        assert dropped not in reduced
    data = json.loads(reduced)
    assert data["document"]["tracking"] == {
        "id": "EX-2024-0001",
        "status": "final",
        "version": "2",
        "initial_release_date": "2024-04-12T06:55:00Z",
        "current_release_date": "2024-05-01T00:00:00Z",
    }
    assert data["document"]["distribution"] == {"tlp": {"label": "CLEAR"}}
    (vuln,) = data["vulnerabilities"]
    assert vuln["cve"] == "CVE-2024-3400"
    assert vuln["cwe"] == {"id": "CWE-77"}
    assert vuln["product_status_counts"] == {"known_affected": 2, "fixed": 1}
    assert vuln["scores"][0]["baseScore"] == 10.0


def test_reduction_is_deterministic_and_canonical() -> None:
    body = csaf_document("EX-2024-0001", "CVE-2024-3400")
    assert reduce_csaf(body) == reduce_csaf(body)
    reduced = reduce_csaf(body)
    canonical = json.dumps(json.loads(reduced), sort_keys=True, separators=(",", ":"))
    assert reduced == canonical.encode()


@pytest.mark.parametrize(
    "body", [b"<html>not found</html>", b'{"document": {"tracking": {"id": "X"}}}', b"[]"]
)
def test_reduction_refuses_what_is_not_a_csaf_document(body: bytes) -> None:
    with pytest.raises(ReductionError):
        reduce_csaf(body)


def test_recorded_fixtures_are_reductions_without_text() -> None:
    for path in (FIXTURES / "reduced").glob("*.json"):
        data = json.loads(path.read_bytes())
        assert set(data) == {"document", "vulnerabilities"}, path.name
        assert "notes" not in data["document"], path.name
        assert all("notes" not in v for v in data["vulnerabilities"]), path.name
        assert b"Copyright" not in path.read_bytes(), path.name


# Crawler --------------------------------------------------------------------------------------


def test_registered_under_its_id() -> None:
    assert isinstance(discover_crawlers()["csaf"], CsafCrawler)
    assert isinstance(discover_parsers()["csaf"], CsafParser)


def test_recorded_listings_parse() -> None:
    assert directory_urls((FIXTURES / "provider-metadata.json").read_bytes()) == [DIRECTORY]
    changes = changed_documents((FIXTURES / "changes.csv").read_bytes())
    assert len(changes) > 500
    assert ("2024/cve-2024-3400.json", datetime(2026, 12, 8, 18, 44, 23, 561000, UTC)) in changes


def test_first_run_stores_listings_as_served_and_documents_reduced() -> None:
    docs, skipped = crawl(
        routes(
            listing(
                ("2024/a.json", "2026-01-02T00:00:00Z"), ("2025/b.json", "2026-01-01T00:00:00Z")
            ),
            {
                "2024/a.json": csaf_document("EX-A", "CVE-2024-0001"),
                "2025/b.json": csaf_document("EX-B", "CVE-2025-0002"),
            },
        )
    )
    assert skipped == []
    assert [d.raw.url for d in docs] == [
        METADATA_URL,
        CHANGES_URL,
        f"{DIRECTORY}2024/a.json",
        f"{DIRECTORY}2025/b.json",
    ]
    assert [d.raw.reduced_by for d in docs] == [None, None, CSAF_FACTS.id, CSAF_FACTS.id]
    assert all(PLACEHOLDER.encode() not in d.body for d in docs)


def test_later_runs_fetch_only_new_or_changed_documents() -> None:
    last = datetime(2026, 1, 1, 12, tzinfo=UTC)
    changes = listing(
        ("2024/old.json", "2025-06-01T00:00:00Z"),  # stored, unchanged
        ("2024/revised.json", "2026-01-01T13:00:00Z"),  # stored, changed since the last run
        ("2025/new.json", "2025-06-01T00:00:00Z"),  # never stored
    )
    served = routes(
        changes,
        {
            "2024/revised.json": csaf_document("EX-R", "CVE-2024-0003"),
            "2025/new.json": csaf_document("EX-N", "CVE-2025-0004"),
        },
    )
    seen = frozenset({f"{DIRECTORY}2024/old.json", f"{DIRECTORY}2024/revised.json"})
    docs, _ = crawl(served, seen=seen, last_success=last)
    assert [d.raw.url for d in docs[2:]] == [
        f"{DIRECTORY}2024/revised.json",
        f"{DIRECTORY}2025/new.json",
    ]


def test_a_document_that_fails_or_cannot_be_reduced_is_skipped() -> None:
    served = routes(
        listing(
            ("2024/gone.json", "2026-01-01T00:00:00Z"),
            ("2024/html.json", "2026-01-01T00:00:00Z"),
            ("2024/ok.json", "2026-01-01T00:00:00Z"),
        ),
        {
            "2024/html.json": b'{"not": "csaf"}',
            "2024/ok.json": csaf_document("EX-OK", "CVE-2024-0005"),
        },
    )
    served[f"{DIRECTORY}2024/gone.json"] = Fixture(b"{}", status=500)
    docs, skipped = crawl(served)
    assert [d.raw.url for d in docs[2:]] == [f"{DIRECTORY}2024/ok.json"]
    assert [s.split(" (")[0] for s in skipped] == [
        f"{DIRECTORY}2024/gone.json",
        f"{DIRECTORY}2024/html.json",
    ]


def test_a_provider_that_is_down_fails_the_run() -> None:
    paths = [f"2024/d{i}.json" for i in range(MAX_FAILURES + 1)]
    served = routes(listing(*((p, "2026-01-01T00:00:00Z") for p in paths)), {})
    for p in paths:
        served[f"{DIRECTORY}{p}"] = Fixture(b"{}", status=503)
    with pytest.raises(RuntimeError, match="documents failed"):
        crawl(served)


@pytest.mark.parametrize(
    "row",
    ['"../../etc/passwd.json","2026-01-01T00:00:00Z"', '"https://evil.example/a.json","2026"'],
)
def test_listing_paths_stay_inside_the_directory(row: str) -> None:
    with pytest.raises(ValueError, match=r"unexpected changes\.csv row"):
        changed_documents(row.encode())


def test_rolie_only_providers_are_refused() -> None:
    feeds: dict[str, Any] = {"distributions": [{"rolie": {"feeds": []}}]}
    with pytest.raises(UnsupportedDistributionError):
        directory_urls(json.dumps(feeds).encode())


# Parser ---------------------------------------------------------------------------------------


def test_listings_yield_nothing() -> None:
    raw = reduced_raw("changes.csv", b"").model_copy(update={"reduced_by": None})
    ctx = ParseContext(CsafParser.meta, raw, CsafCrawler.meta.license)
    assert list(CsafParser().parse(b'"2024/a.json","2026-01-01T00:00:00Z"\n', ctx)) == []


def test_a_recorded_vex_document_for_one_cve() -> None:
    advisory = fixture_advisory("cve-2024-3400")
    assert advisory.id == make_id("x-ledger-advisory", "palo-alto-networks", "CVE-2024-3400")
    assert advisory.vendor_id == make_id("identity", "palo-alto-networks")
    assert advisory.initial_release == datetime(2024, 4, 12, 6, 55, tzinfo=UTC)
    assert advisory.current_release == datetime(2026, 12, 8, 19, 6, 11, 133000, tzinfo=UTC)
    assert (advisory.status, advisory.version, advisory.tlp) == ("final", "1", "CLEAR")
    assert advisory.cve_ids == ["CVE-2024-3400"]
    assert advisory.not_affected_cve_ids == []
    assert (advisory.cvss_base_score, advisory.cvss_version, advisory.cvss_severity) == (
        10.0,
        "4.0",
        "CRITICAL",
    )
    assert advisory.document_url == f"{DIRECTORY}2024/cve-2024-3400.json"
    assert advisory.provenance.confidence == CSAF_CONFIDENCE
    assert advisory.provenance.license == "LicenseRef-Vendor-CSAF-Facts"


def test_the_highest_score_wins_within_a_version() -> None:
    assert fixture_advisory("cve-2025-0108").cvss_base_score == 8.8  # also scored 5.9


def test_a_third_party_component_bulletin_lists_many_cves() -> None:
    advisory = fixture_advisory("pan-sa-2026-0005")
    assert advisory.tracking_id == "PAN-SA-2026-0005"
    assert len(advisory.cve_ids) == 12
    assert advisory.cvss_base_score is None  # the bulletin scores none of them


def test_not_affected_and_under_investigation_cves_are_kept_apart() -> None:
    doc = json.loads(
        reduce_csaf(csaf_document("EX-V", "CVE-2024-0001", "CVE-2024-0002", "CVE-2024-0003"))
    )
    doc["vulnerabilities"][1]["product_status_counts"] = {"known_not_affected": 4}
    doc["vulnerabilities"][2]["product_status_counts"] = {"under_investigation": 1}
    (advisory,) = parse("2024/ex-v.json", json.dumps(doc).encode())
    assert advisory.cve_ids == ["CVE-2024-0001"]
    assert advisory.not_affected_cve_ids == ["CVE-2024-0002"]


def test_a_newer_cvss_version_outranks_a_higher_older_score() -> None:
    doc = json.loads(reduce_csaf(csaf_document("EX-S", "CVE-2024-0001")))
    doc["vulnerabilities"][0]["scores"].append(
        {"version": "4.0", "baseScore": 6.1, "baseSeverity": "MEDIUM"}
    )
    (advisory,) = parse("2024/ex-s.json", json.dumps(doc).encode())
    assert (advisory.cvss_base_score, advisory.cvss_version) == (6.1, "4.0")


def test_unknown_reductions_and_hosts_are_refused() -> None:
    body = reduce_csaf(csaf_document("EX-A", "CVE-2024-0001"))
    raw = reduced_raw("2024/a.json", body)
    with pytest.raises(ValueError, match="reduced by"):
        list(
            CsafParser().parse(
                body,
                ParseContext(
                    CsafParser.meta, raw.model_copy(update={"reduced_by": "csaf-facts/9"}), "x"
                ),
            )
        )
    elsewhere = raw.model_copy(update={"url": "https://other.example.com/a.json"})
    with pytest.raises(ValueError, match="not a known CSAF provider"):
        list(CsafParser().parse(body, ParseContext(CsafParser.meta, elsewhere, "x")))
