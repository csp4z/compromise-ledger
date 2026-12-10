"""``csaf-facts/1``: what is kept of a CSAF 2.0 document (ADR 0009).

An allowlist. From ``document``: category, CSAF version, title, publisher (category, name,
namespace), TLP label, and tracking (ID, status, version, initial and current release dates).
Per vulnerability: the CVE ID, the CWE ID, the number of products in each product-status
category, and each CVSS score's version, base score, base severity, and vector. Everything
else (notes, remediations, threats, references, acknowledgments, the product tree, revision
history, the copyright text) is dropped. Bump the version whenever this keeps other fields.
"""

import json
from typing import Any, cast

from ledger_crawl import Reduction, ReductionError

REDUCTION_ID = "csaf-facts/1"
PUBLISHER_FIELDS = ("category", "name", "namespace")
TRACKING_FIELDS = ("id", "status", "version", "initial_release_date", "current_release_date")

CVSS_KEYS = ("cvss_v4", "cvss_v3", "cvss_v2")
CVSS_FIELDS = ("version", "baseScore", "baseSeverity", "vectorString")

type Json = dict[str, Any]


def _pick(source: Json, fields: tuple[str, ...]) -> Json:
    return {k: source[k] for k in fields if source.get(k) is not None}


def _obj(value: Any) -> Json:
    return cast(Json, value) if isinstance(value, dict) else {}


def _list(value: Any) -> list[Json]:
    items = cast(list[Any], value) if isinstance(value, list) else []
    return [cast(Json, item) for item in items if isinstance(item, dict)]


def _vulnerability(vuln: Json) -> Json:
    kept: Json = {}
    if isinstance(vuln.get("cve"), str):
        kept["cve"] = vuln["cve"]
    cwe = _obj(vuln.get("cwe"))
    if isinstance(cwe.get("id"), str):
        kept["cwe"] = {"id": cwe["id"]}
    status = {
        category: len(cast(list[Any], products))
        for category, products in _obj(vuln.get("product_status")).items()
        if isinstance(products, list)
    }
    if status:
        kept["product_status_counts"] = status
    scores = [
        _pick(_obj(score.get(key)), CVSS_FIELDS)
        for score in _list(vuln.get("scores"))
        for key in CVSS_KEYS
        if key in score
    ]
    if scores:
        kept["scores"] = scores
    return kept


def reduce_csaf(body: bytes) -> bytes:
    """The facts of a CSAF document, as canonical JSON (sorted keys, no spaces, UTF-8)."""
    try:
        doc = _obj(json.loads(body))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ReductionError(f"not JSON: {exc}") from exc
    document = _obj(doc.get("document"))
    tracking = _obj(document.get("tracking"))
    missing = [f for f in TRACKING_FIELDS if not tracking.get(f)]
    if missing:
        raise ReductionError(f"no document.tracking {', '.join(missing)}: not a CSAF document")
    kept: Json = {
        "document": {
            **_pick(document, ("category", "csaf_version", "title")),
            "publisher": _pick(_obj(document.get("publisher")), PUBLISHER_FIELDS),
            "tracking": _pick(tracking, TRACKING_FIELDS),
        },
        "vulnerabilities": [_vulnerability(v) for v in _list(doc.get("vulnerabilities"))],
    }
    tlp = _obj(_obj(document.get("distribution")).get("tlp"))
    if isinstance(tlp.get("label"), str):
        kept["document"]["distribution"] = {"tlp": {"label": tlp["label"]}}
    return json.dumps(kept, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


CSAF_FACTS = Reduction(id=REDUCTION_ID, apply=reduce_csaf)
