"""STIX 2.1 property extensions for what the standard has no field for (ADR 0004).

Each model is the content of one extension in an exported object, and its JSON Schema is the one
its ``extension-definition`` object points to. Change a model additively, and bump the
extension's ``version`` in :data:`EXTENSIONS` when you do.
"""

from dataclasses import dataclass
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ledger_schemas.ids import make_id
from ledger_schemas.types import (
    Confidence,
    CvssSeverity,
    HttpUrlStr,
    IncidentStatus,
    Probability,
    RansomwareUse,
    SecAccession,
    SecCik,
    Sha256Hex,
    Slug,
    SsvcAutomatable,
    SsvcExploitation,
    SsvcTechnicalImpact,
    UtcDatetime,
)


class StixExtension(BaseModel):
    """Base of the project's STIX property extensions."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    extension_type: Literal["property-extension"] = "property-extension"


class StixProvenanceExtension(StixExtension):
    """Where an object's facts came from. An object merged from several sources lists each
    source's values; the lists are sorted, and their positions don't correspond."""

    parser_ids: list[str] = Field(min_length=1)
    parser_version: str | None = Field(
        default=None, description="Left out where the object merges several parsers' records."
    )
    source_urls: list[HttpUrlStr] = Field(min_length=1)
    raw_document_ids: list[Sha256Hex] = Field(min_length=1)
    crawled_at: UtcDatetime = Field(description="The latest crawl of any of the sources.")
    confidence: Confidence
    licenses: list[str] = Field(
        min_length=1, description="Upstream licenses (SPDX IDs or LicenseRef-*)."
    )


class StixVulnerabilityExtension(StixExtension):
    """A CVE's KEV listing, scores, and dates."""

    published: UtcDatetime | None = None
    last_modified: UtcDatetime | None = None
    cve_assigner: str | None = Field(default=None, description="The CNA that assigned the CVE ID.")
    cve_reserved: UtcDatetime | None = None
    cvss_v3_base_score: float | None = Field(default=None, ge=0, le=10)
    cvss_v3_severity: CvssSeverity | None = None
    nvd_cvss_v3_base_score: float | None = Field(default=None, ge=0, le=10)
    cna_cvss_v3_base_score: float | None = Field(default=None, ge=0, le=10)
    in_kev: bool = Field(description="In CISA's Known Exploited Vulnerabilities catalog.")
    kev_date_added: date | None = None
    kev_due_date: date | None = None
    kev_ransomware_use: RansomwareUse | None = None
    ssvc_exploitation: SsvcExploitation | None = None
    ssvc_automatable: SsvcAutomatable | None = None
    ssvc_technical_impact: SsvcTechnicalImpact | None = None
    epss_before_kev: Probability | None = Field(
        default=None, description="EPSS score on the day before the KEV listing."
    )
    epss_percentile_before_kev: Probability | None = None
    epss_score_date: date | None = None
    disputed: Literal[True] | None = Field(
        default=None, description="Present only while the record is contested (CORRECTIONS.md)."
    )
    dispute_note: str | None = Field(default=None, description="What is contested.")


class StixIdentityExtension(StixExtension):
    """Why an organization is in the dataset: as a product vendor, or as an SEC filer that
    disclosed an incident."""

    role: Literal["vendor", "sec-filer"]
    vendor_slug: Slug | None = None
    is_security_vendor: bool | None = Field(
        default=None, description="On the curated security-vendor list. Vendors only."
    )
    sec_cik: SecCik | None = None
    tickers: list[str] | None = Field(default=None, min_length=1)


class StixIncidentExtension(StixExtension):
    """An incident disclosed to the SEC. ``status`` says who asserts it (DATA_POLICY.md)."""

    status: IncidentStatus
    first_disclosed_on: date
    last_filed_on: date
    material: bool = Field(description="At least one filing is under Form 8-K Item 1.05.")
    sec_accessions: list[SecAccession] = Field(min_length=1)
    via_third_party: bool = Field(
        description="It happened at a vendor or service provider, not in the filer's own systems."
    )
    third_party: str | None = Field(
        default=None, description="The third party, only when a filing names it."
    )
    disputed: Literal[True] | None = Field(
        default=None, description="Present only while the record is contested (CORRECTIONS.md)."
    )
    dispute_note: str | None = Field(default=None, description="What is contested.")


@dataclass(frozen=True, slots=True)
class ExtensionInfo:
    """What an ``extension-definition`` object says about one extension."""

    key: str
    """Natural key of its ID, and the name of its file in ``schemas/json/``. Never changes."""
    model: type[StixExtension]
    name: str
    version: str

    @property
    def id(self) -> str:
        return make_id("extension-definition", self.key)


EXTENSIONS: tuple[ExtensionInfo, ...] = (
    ExtensionInfo(
        "stix_provenance_extension",
        StixProvenanceExtension,
        "Compromise Ledger provenance",
        "1.0.0",
    ),
    ExtensionInfo(
        "stix_vulnerability_extension",
        StixVulnerabilityExtension,
        "Compromise Ledger vulnerability",
        "1.1.0",
    ),
    ExtensionInfo(
        "stix_identity_extension",
        StixIdentityExtension,
        "Compromise Ledger identity",
        "1.0.0",
    ),
    ExtensionInfo(
        "stix_incident_extension",
        StixIncidentExtension,
        "Compromise Ledger incident",
        "1.1.0",
    ),
)
