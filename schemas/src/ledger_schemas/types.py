"""Constrained field types and vocabularies shared across models."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, AwareDatetime, Field, StringConstraints

from ledger_schemas.ids import ID_PATTERN


def _to_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


UtcDatetime = Annotated[AwareDatetime, AfterValidator(_to_utc)]
"""Timezone-aware datetime, normalized to UTC. Naive datetimes are rejected."""

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=128)]
"""Lower-case, hyphen-separated canonical name. Part of natural keys, so it must never change."""

StixId = Annotated[str, StringConstraints(pattern=ID_PATTERN)]
Sha256Hex = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
HttpUrlStr = Annotated[str, StringConstraints(pattern=r"^https?://\S+$", max_length=2048)]
CveId = Annotated[str, StringConstraints(pattern=r"^CVE-\d{4}-\d{4,}$")]
CweId = Annotated[str, StringConstraints(pattern=r"^(CWE-\d+|NVD-CWE-Other|NVD-CWE-noinfo)$")]
Confidence = Annotated[int, Field(ge=0, le=100)]
"""STIX confidence scale."""
SecCik = Annotated[str, StringConstraints(pattern=r"^\d{10}$")]
"""SEC Central Index Key, zero-padded to 10 digits as EDGAR writes it."""
SecAccession = Annotated[str, StringConstraints(pattern=r"^\d{10}-\d{2}-\d{6}$")]
"""EDGAR accession number: one filing."""
CpeVendor = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9._-]*$", max_length=128)]
"""The vendor part of a CPE 2.3 name, as NVD writes it (``paloaltonetworks``)."""


# STIX 2.1 relationship types used so far. Extend additively.
RelationshipType = Literal["has"]

CvssSeverity = Literal["NONE", "LOW", "MEDIUM", "HIGH", "CRITICAL"]

# CISA KEV `knownRansomwareCampaignUse`. "unknown" is not "no", so this stays a vocabulary.
RansomwareUse = Literal["known", "unknown"]

# What a CVE count covers: every CVE NVD matches to the vendor, or only those in KEV.
CveCountScope = Literal["all", "kev"]

# dispute: the record stays published, marked as contested, while a request is reviewed.
CorrectionAction = Literal["suppress", "amend", "dispute"]
CorrectionReason = Literal[
    "inaccurate", "outdated", "misattributed", "disputed", "retracted", "out-of-policy"
]

# Incident status (DATA_POLICY.md): who has asserted it. Status only moves forward.
IncidentStatus = Literal["claimed", "reported", "confirmed"]

# Who produced the CVSS score a row carries: NVD's analysts, the CVE's assigning CNA, or
# another party (an ADP, or a third source NVD lists).
CvssScorer = Literal["nvd", "cna", "other"]

# CISA's SSVC decision points for a CVE, from its Vulnrichment container in the CVE record.
SsvcExploitation = Literal["none", "poc", "active"]
SsvcAutomatable = Literal["no", "yes"]
SsvcTechnicalImpact = Literal["partial", "total"]

Probability = Annotated[float, Field(ge=0, le=1)]

# Where a breach notice was filed (ISO 3166-2). Extend additively.
Jurisdiction = Literal["US-WA"]
# What the notifying organization says caused the breach, and for cyberattacks, the kind.
BreachCause = Literal["cyberattack", "unauthorized-access", "theft-or-mistake"]
AttackType = Literal["ransomware", "malware", "phishing", "skimmer", "other", "unknown"]

# Entity resolution (Phase 2): where a name comes from, and what it can resolve to.
# breach-notice: the notifier named on a breach notice. Never published by name.
NameKind = Literal["cna", "sec", "third-party", "breach-notice"]
EntityType = Literal["vendor", "org"]
# core: equal once bracketed asides, trade names, and notice labels are removed.
ResolutionRule = Literal["alias", "cpe", "normalized", "squashed", "prefix", "core"]

SecForm = Literal["8-K", "8-K/A"]
# 1.05: material cybersecurity incident. 8.01: other events, where most cyber disclosures have
# gone since SEC staff guidance in May 2024.
SecItem = Literal["1.05", "8.01"]

# CSAF 2.0 document status (document.tracking.status).
AdvisoryStatus = Literal["draft", "interim", "final"]
# Traffic Light Protocol label of a published document: TLP 2.0 names, plus WHITE, which CSAF
# 2.0 still uses for what TLP 2.0 calls CLEAR.
TlpLabel = Literal["CLEAR", "WHITE", "GREEN", "AMBER", "AMBER+STRICT", "RED"]
# CVSS specification version a score follows.
CvssVersion = Literal["2.0", "3.0", "3.1", "4.0"]
# A projection applied to a fetched body before it is stored (ADR 0009): name/version.
ReductionId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]+/\d+$", max_length=64)]
