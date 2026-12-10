"""Parses ``csaf-facts/1`` documents (see ``reduce.py``) into ``Advisory`` rows.

The provider metadata and ``changes.csv`` are navigation and yield nothing. The parser is
incremental: a revised document replaces the advisory's row, since the newest document for an
advisory ID wins.
"""

import json
import re
from collections.abc import Iterator
from datetime import datetime
from importlib.metadata import version
from typing import Any, cast, get_args

from ledger_crawl import ParseContext, ParserMeta
from ledger_schemas import Advisory, make_id
from ledger_schemas.types import AdvisoryStatus, CvssSeverity, CvssVersion, TlpLabel

from ledger_crawler_csaf.providers import provider_for
from ledger_crawler_csaf.reduce import REDUCTION_ID

# The vendor's own statement about its own products: below NVD's analysis (97) and the CVE
# List (96), level with the curated seeds.
CSAF_CONFIDENCE = 90
CVE = re.compile(r"^CVE-\d{4}-\d{4,}$")
CWE = re.compile(r"^CWE-\d+$")
AFFECTED = frozenset(
    {"known_affected", "fixed", "first_affected", "last_affected", "first_fixed", "recommended"}
)
NOT_AFFECTED = "known_not_affected"
# Newest first; scores are compared only within one version.
CVSS_ORDER: tuple[CvssVersion, ...] = ("4.0", "3.1", "3.0", "2.0")

type Json = dict[str, Any]


def _obj(value: Any) -> Json:
    return cast(Json, value) if isinstance(value, dict) else {}


def _when(value: Any) -> datetime:
    return datetime.fromisoformat(str(value))


def _cves(vulnerabilities: list[Json]) -> tuple[list[str], list[str]]:
    affected: set[str] = set()
    not_affected: set[str] = set()
    for vuln in vulnerabilities:
        cve = vuln.get("cve")
        if not isinstance(cve, str) or not CVE.match(cve):
            continue
        status = {k for k, n in _obj(vuln.get("product_status_counts")).items() if n}
        if status & AFFECTED:
            affected.add(cve)
        elif status == {NOT_AFFECTED}:
            not_affected.add(cve)
    return sorted(affected), sorted(not_affected - affected)


def _cvss(
    vulnerabilities: list[Json],
) -> tuple[float | None, CvssVersion | None, CvssSeverity | None]:
    scores = [_obj(s) for v in vulnerabilities for s in cast(list[Any], v.get("scores") or [])]
    for cvss_version in CVSS_ORDER:
        same = [
            s for s in scores if s.get("version") == cvss_version and s.get("baseScore") is not None
        ]
        if same:
            best = max(same, key=lambda s: float(s["baseScore"]))
            severity = str(best.get("baseSeverity", "")).upper()
            return (
                float(best["baseScore"]),
                cvss_version,
                cast(CvssSeverity, severity) if severity in get_args(CvssSeverity) else None,
            )
    return None, None, None


class CsafParser:
    meta = ParserMeta(
        id="csaf",
        version=version("ledger-crawler-csaf"),
        source_id="csaf",
        confidence=CSAF_CONFIDENCE,
        mode="incremental",
    )

    def parse(self, body: bytes, ctx: ParseContext) -> Iterator[Advisory]:
        if ctx.raw.reduced_by is None:
            return  # provider-metadata.json or changes.csv
        if ctx.raw.reduced_by != REDUCTION_ID:
            raise ValueError(f"{ctx.raw.url}: reduced by {ctx.raw.reduced_by}, not {REDUCTION_ID}")
        provider = provider_for(ctx.raw.url)
        if provider is None:
            raise ValueError(f"{ctx.raw.url}: not a known CSAF provider")
        doc = _obj(json.loads(body))
        document = _obj(doc.get("document"))
        tracking = _obj(document.get("tracking"))
        vulnerabilities = [_obj(v) for v in cast(list[Any], doc.get("vulnerabilities") or [])]
        affected, not_affected = _cves(vulnerabilities)
        score, cvss_version, severity = _cvss(vulnerabilities)
        tlp = _obj(_obj(document.get("distribution")).get("tlp")).get("label")
        cwes = {_obj(v.get("cwe")).get("id") for v in vulnerabilities}
        yield Advisory(
            vendor_id=make_id("identity", provider.vendor_slug),
            vendor_slug=provider.vendor_slug,
            tracking_id=str(tracking["id"]),
            title=document.get("title"),
            status=cast(AdvisoryStatus, tracking["status"]),
            version=str(tracking["version"]),
            initial_release=_when(tracking["initial_release_date"]),
            current_release=_when(tracking["current_release_date"]),
            tlp=cast(TlpLabel, tlp) if tlp in get_args(TlpLabel) else None,
            document_url=ctx.raw.url,
            cve_ids=affected,
            not_affected_cve_ids=not_affected,
            cwe_ids=sorted(c for c in cwes if isinstance(c, str) and CWE.match(c)),
            cvss_base_score=score,
            cvss_version=cvss_version,
            cvss_severity=severity,
            provenance=ctx.provenance(),
        )
