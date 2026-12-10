"""Operational tables: run history, unresolved names, and the published STIX versions."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ledger_schemas.types import Slug, UtcDatetime

RunKind = Literal["crawl", "parse", "resolve", "build", "export"]
# partial: a crawl that skipped some items after transient failures and stored the rest.
RunStatus = Literal["succeeded", "partial", "failed"]


class CrawlRun(BaseModel):
    """A row of ``ops.crawl_runs``: one per pipeline step run (crawl, parse, resolve, ...)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str = Field(description="'<kind>:<source_id>:<started_at, compact UTC>'.")
    kind: RunKind
    source_id: Slug
    plugin_version: str = Field(min_length=1, max_length=64)
    started_at: UtcDatetime
    finished_at: UtcDatetime
    status: RunStatus
    documents: int = Field(ge=0, description="Documents fetched (crawl) or parsed (parse).")
    records: int = Field(ge=0, description="Silver records written (parse only).")
    error: str | None = Field(
        default=None, max_length=2000, description="Why it failed, or what a partial crawl skipped."
    )


class UnresolvedVendorName(BaseModel):
    """A row of ``ops.unresolved_vendor_names``: a source's vendor name with no seed match.

    Published so readers can see what the vendor counts leave out, and so aliases get added.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    vendor_name: str = Field(min_length=1, max_length=256)
    mentions: int = Field(ge=1)
    parser_ids: list[Slug] = Field(min_length=1)


class StixVersion(BaseModel):
    """A row of ``ops.stix_versions``: the version of a STIX object last published, and when it
    was added to the feed (ADR 0010). A later version replaces it.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    object_id: str = Field(min_length=1, max_length=256)
    stix_type: str = Field(min_length=1, max_length=250)
    version: UtcDatetime = Field(
        description="`modified`; else `created`; else `date_added`, for objects with neither."
    )
    date_added: UtcDatetime = Field(
        description="When this version joined the feed. Unique, in whole milliseconds."
    )
    revoked: bool = Field(description="Withdrawn by a correction. Permanent in STIX.")
    object: str = Field(min_length=2, description="The STIX object, as JSON.")
