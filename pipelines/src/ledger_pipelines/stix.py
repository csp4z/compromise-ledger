"""Projects gold tables into one STIX 2.1 bundle (ADR 0004). The mapping is in ``docs/STIX.md``.

It reads gold only: corrections are already applied there, and no gold table holds a
breach-notice name (DATA_POLICY.md), so neither can be missed here. The same tables always give
the same bundle, byte for byte.
"""

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, time
from typing import Any
from urllib.parse import urlsplit

import pyarrow as pa
from ledger_schemas import make_id
from ledger_schemas.stix import (
    EXTENSIONS,
    StixExtension,
    StixIdentityExtension,
    StixIncidentExtension,
    StixProvenanceExtension,
    StixVulnerabilityExtension,
)

INPUTS = (
    "vulnerabilities",
    "vendors",
    "kev_vendor_products",
    "kev_vendor_advisories",
    "incidents",
    "incident_filings",
    "entity_links",
    "corrections_log",
)
"""The gold tables the bundle is made from."""

FILE_NAME = "stix-bundle.json"

REPO_URL = "https://github.com/csp4z/compromise-ledger"
SCHEMA_URL = "https://raw.githubusercontent.com/csp4z/compromise-ledger/main/schemas/json"

# `created` of objects with no date of their own: when the dataset began (ADR 0004).
DATASET_BEGAN = datetime(2026, 10, 24, tzinfo=UTC)
# No object is `modified` before this. Move it forward when this mapping changes, or consumers
# would see different content under a version they already have.
MAPPING_MODIFIED = datetime(2026, 12, 10, tzinfo=UTC)

# Defined by the STIX 2.1 specification; TLP 2.0 calls it TLP:CLEAR.
TLP_WHITE: dict[str, Any] = {
    "type": "marking-definition",
    "spec_version": "2.1",
    "id": "marking-definition--613f2e26-407d-48c7-9eca-b8e91df99dc9",
    "created": "2017-01-20T00:00:00.000Z",
    "definition_type": "tlp",
    "name": "TLP:WHITE",
    "definition": {"tlp": "white"},
}
PROJECT_ID = make_id("identity", "project", "compromise-ledger")
LICENSE_MARKING_ID = make_id("marking-definition", "license", "CC-BY-4.0")
MARKINGS = [TLP_WHITE["id"], LICENSE_MARKING_ID]

_EXTENSION_IDS = {info.model: info.id for info in EXTENSIONS}

Row = Mapping[str, Any]


def _timestamp(value: datetime | date) -> str:
    """RFC 3339 in UTC with milliseconds, as STIX requires for ``created`` and ``modified``."""
    if not isinstance(value, datetime):
        value = datetime.combine(value, time(), UTC)
    return value.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _split(value: str | None) -> list[str]:
    """A gold column's ``;``-separated list."""
    return [part for part in (value or "").split(";") if part]


def _extensions(*parts: StixExtension) -> dict[str, Any]:
    return {_EXTENSION_IDS[type(p)]: p.model_dump(mode="json", exclude_none=True) for p in parts}


def _provenance(row: Row) -> StixProvenanceExtension:
    """Provenance of a gold row, whether it has one source or merges several."""
    merged = "source_urls" in row
    parsers = row["sources"] if merged else row["parser_id"]
    return StixProvenanceExtension(
        parser_ids=_split(parsers),
        parser_version=row.get("parser_version"),
        source_urls=_split(row["source_urls"]) if merged else [row["source_url"]],
        raw_document_ids=_split(row["raw_document_ids"] if merged else row["raw_document_id"]),
        crawled_at=row["crawled_at"],
        confidence=row["confidence"],
        licenses=_split(row["licenses"] if merged else row["license"]),
    )


def _url_references(urls: Iterable[str]) -> list[dict[str, str]]:
    return [{"source_name": urlsplit(url).hostname or "source", "url": url} for url in urls]


class _Builder:
    def __init__(self, corrections: Iterable[Row]) -> None:
        self.objects: dict[str, dict[str, Any]] = {}
        self._corrected: dict[str, datetime] = {}
        for row in corrections:
            target, decided = row["target_id"], row["decided_at"]
            self._corrected[target] = max(decided, self._corrected.get(target, decided))

    def add(
        self,
        object_id: str,
        *extensions: StixExtension,
        provenance: StixProvenanceExtension,
        created: datetime | date,
        corrected_by: Iterable[str] = (),
        **properties: Any,
    ) -> str:
        """Add one domain or relationship object. ``corrected_by``: other records whose
        corrections change this object, so that it gets a new version with them."""
        start = _timestamp(created)
        decided = [self._corrected.get(i) for i in (object_id, *corrected_by)]
        latest = max(provenance.crawled_at, MAPPING_MODIFIED, *(d for d in decided if d))
        self._put(
            {
                "type": object_id.partition("--")[0],
                "spec_version": "2.1",
                "id": object_id,
                "created_by_ref": PROJECT_ID,
                "created": start,
                "modified": max(start, _timestamp(latest)),
                **properties,
                "confidence": provenance.confidence,
                "object_marking_refs": MARKINGS,
                "extensions": _extensions(provenance, *extensions),
            }
        )
        return object_id

    def relate(
        self,
        relationship_type: str,
        source: str,
        target: str,
        *,
        provenance: StixProvenanceExtension,
        created: datetime | date,
        corrected_by: Iterable[str] = (),
        description: str | None = None,
    ) -> None:
        self.add(
            make_id("relationship", relationship_type, source, target),
            provenance=provenance,
            created=created,
            corrected_by=corrected_by,
            relationship_type=relationship_type,
            source_ref=source,
            target_ref=target,
            **({"description": description} if description else {}),
        )

    def add_software(
        self, object_id: str, *, name: str, vendor: str, provenance: StixProvenanceExtension
    ) -> None:
        """Software is a cyber-observable object: it has no versioning or confidence fields."""
        self._put(
            {
                "type": "software",
                "spec_version": "2.1",
                "id": object_id,
                "name": name,
                "vendor": vendor,
                "object_marking_refs": MARKINGS,
                "extensions": _extensions(provenance),
            }
        )

    def _put(self, obj: dict[str, Any]) -> None:
        if obj["id"] in self.objects:
            raise ValueError(f"two STIX objects have the ID {obj['id']}")
        self.objects[obj["id"]] = obj


def _preamble() -> list[dict[str, Any]]:
    """The objects every bundle needs: who publishes it, its markings, and the extensions."""
    began = _timestamp(DATASET_BEGAN)
    project = {
        "type": "identity",
        "spec_version": "2.1",
        "id": PROJECT_ID,
        "created": began,
        "modified": _timestamp(MAPPING_MODIFIED),
        "name": "Compromise Ledger",
        "description": "An open dataset of security incidents and security-vendor product flaws.",
        "identity_class": "organization",
        "external_references": [{"source_name": "Compromise Ledger", "url": REPO_URL}],
        "object_marking_refs": MARKINGS,
    }
    license_marking = {
        "type": "marking-definition",
        "spec_version": "2.1",
        "id": LICENSE_MARKING_ID,
        "created_by_ref": PROJECT_ID,
        "created": began,
        "definition_type": "statement",
        "name": "CC BY 4.0",
        "definition": {
            "statement": f"Compromise Ledger ({REPO_URL}), CC BY 4.0. Preserve source attribution "
            "and status labels; upstream sources keep their own terms."
        },
    }
    definitions = [
        {
            "type": "extension-definition",
            "spec_version": "2.1",
            "id": info.id,
            "created_by_ref": PROJECT_ID,
            "created": began,
            "modified": _timestamp(info.modified),
            "name": info.name,
            "description": " ".join((info.model.__doc__ or "").split()),
            "schema": f"{SCHEMA_URL}/{info.key}.schema.json",
            "version": info.version,
            "extension_types": ["property-extension"],
            "object_marking_refs": MARKINGS,
        }
        for info in EXTENSIONS
    ]
    return [TLP_WHITE, license_marking, project, *definitions]


def _add_vulnerabilities(out: _Builder, rows: Iterable[Row], advisories: Iterable[Row]) -> None:
    by_cve: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in advisories:
        if row["advisory_url"]:
            reference = {
                "source_name": f"{row['vendor_name']} advisory",
                "url": row["advisory_url"],
            }
            # Some vendors name an advisory after its CVE. STIX allows a CVE ID as external_id
            # only where source_name is "cve", and that reference is already there.
            if not row["advisory_tracking_id"].upper().startswith("CVE-"):
                reference["external_id"] = row["advisory_tracking_id"]
            by_cve[row["cve_id"]].append(reference)
    fields = StixVulnerabilityExtension.model_fields.keys() - StixExtension.model_fields.keys()
    for row in rows:
        provenance = _provenance(row)
        out.add(
            row["id"],
            StixVulnerabilityExtension(**{f: row[f] for f in fields}),
            provenance=provenance,
            created=row["kev_date_added"] or row["published"] or DATASET_BEGAN,
            name=row["cve_id"],
            **({"description": row["description"]} if row["description"] else {}),
            external_references=[
                {"source_name": "cve", "external_id": row["cve_id"]},
                *(
                    {"source_name": "cwe", "external_id": cwe}
                    for cwe in _split(row["cwe_ids"])
                    if cwe.startswith("CWE-")  # not NVD's "no information" placeholders
                ),
                *by_cve[row["cve_id"]],
                *_url_references(provenance.source_urls),
            ],
        )


def _add_vendors(out: _Builder, rows: Iterable[Row]) -> None:
    for row in rows:
        provenance = _provenance(row)
        out.add(
            row["vendor_id"],
            StixIdentityExtension(
                role="vendor", vendor_slug=row["slug"], is_security_vendor=row["is_security_vendor"]
            ),
            provenance=provenance,
            created=DATASET_BEGAN,
            name=row["name"],
            identity_class="organization",
            external_references=_url_references(provenance.source_urls),
        )


def _add_products(out: _Builder, rows: Iterable[Row]) -> None:
    """Products with a KEV entry, linked to their vendor and to each vulnerability."""
    for row in rows:
        product, vendor = row["product_id"], row["vendor_id"]
        provenance = _provenance(row)
        if product not in out.objects:
            # Rows are newest first, so this is the newest entry's provenance.
            out.add_software(
                product,
                name=row["product_name"],
                vendor=row["vendor_name"],
                provenance=provenance,
            )
            out.relate(
                "related-to",
                product,
                vendor,
                provenance=provenance,
                created=DATASET_BEGAN,
                description="The product's vendor.",
            )
        out.relate(
            "has",
            product,
            row["vulnerability_id"],
            provenance=provenance,
            created=row["kev_date_added"],
        )


def _add_incidents(out: _Builder, incidents: Iterable[Row], filings: Iterable[Row]) -> None:
    by_incident: dict[str, list[Row]] = defaultdict(list)
    for row in filings:
        by_incident[row["incident_id"]].append(row)
    for row in incidents:
        organization, incident = row["organization_id"], row["incident_id"]
        provenance = _provenance(row)
        if organization not in out.objects:
            out.add(
                organization,
                StixIdentityExtension(
                    role="sec-filer",
                    sec_cik=row["sec_cik"],
                    tickers=_split(row["tickers"]) or None,
                ),
                provenance=provenance,
                created=DATASET_BEGAN,
                name=row["organization_name"],
                identity_class="organization",
                external_references=[{"source_name": "sec-cik", "external_id": row["sec_cik"]}],
            )
        own = sorted(by_incident[incident], key=lambda f: (f["disclosed_on"], f["sec_accession"]))
        filing_ids = [f["filing_id"] for f in own]
        third_party = row["via_third_party"]
        where = (
            " The filing says it happened at a third party, not in the company's own systems."
            if third_party
            else ""
        )
        out.add(
            incident,
            StixIncidentExtension(
                status=row["status"],
                first_disclosed_on=row["first_disclosed_on"],
                last_filed_on=row["last_filed_on"],
                material=row["material"],
                sec_accessions=_split(row["sec_accessions"]),
                via_third_party=third_party,
                third_party=row["third_party"],
            ),
            provenance=provenance,
            created=row["first_disclosed_on"],
            corrected_by=[organization, *filing_ids],
            name=f"{row['organization_name']}: incident disclosed {row['first_disclosed_on']}",
            description=f"A cybersecurity incident {row['organization_name']} disclosed to the SEC "
            f"on Form 8-K.{where}",
            external_references=[
                {
                    "source_name": "SEC EDGAR",
                    "external_id": f["sec_accession"],
                    "url": f["source_url"],
                }
                for f in own
            ],
        )
        # "targets" names the organization attacked. When a filing is marked as a third party's
        # incident, the company was affected, but only "related-to" is true of it.
        out.relate(
            "related-to" if third_party else "targets",
            incident,
            organization,
            provenance=provenance,
            created=row["first_disclosed_on"],
            corrected_by=filing_ids,
        )


def _add_same_organization(out: _Builder, links: Iterable[Row], incidents: Iterable[Row]) -> None:
    """An SEC filer that is also a curated vendor has two identities: link them."""
    ids = {row["organization_name"]: row["organization_id"] for row in incidents}
    for row in links:
        if row["name_kind"] != "sec" or row["target_type"] != "vendor" or row["name"] not in ids:
            continue
        out.relate(
            "duplicate-of",
            ids[row["name"]],
            row["target_id"],
            provenance=_provenance(row),
            created=DATASET_BEGAN,
            description="The same organization, matched by name.",
        )


def build_bundle(gold: Mapping[str, pa.Table]) -> dict[str, Any]:
    """Return the STIX 2.1 bundle for gold tables keyed by name (see :data:`INPUTS`)."""
    rows = {name: gold[name].to_pylist() for name in INPUTS}
    out = _Builder(rows["corrections_log"])
    _add_vulnerabilities(out, rows["vulnerabilities"], rows["kev_vendor_advisories"])
    _add_vendors(out, rows["vendors"])
    _add_products(out, rows["kev_vendor_products"])
    _add_incidents(out, rows["incidents"], rows["incident_filings"])
    _add_same_organization(out, rows["entity_links"], rows["incidents"])
    objects = [*_preamble(), *(out.objects[i] for i in sorted(out.objects))]
    digest = hashlib.sha256(json.dumps(objects, sort_keys=True).encode()).hexdigest()
    return {"type": "bundle", "id": make_id("bundle", digest), "objects": objects}
