"""Fetches CSAF 2.0 advisories from each provider's directory distribution, keeping only their
facts (``csaf-facts/1``, ADR 0009).

Per provider: ``provider-metadata.json``, then each distribution's ``changes.csv`` (every
document's path and when it last changed), then the documents. Both listings are stored as
served: they hold paths, times, and the publisher's contact details, no advisory text. Each
document is reduced before storage.

The first run fetches every listed document and resumes where it stopped if it fails,
because documents already in bronze are skipped. Later runs fetch documents that are new or
changed since the last successful run. The two listings are fetched every run, so a crawl
never returns nothing.
"""

import csv
import io
import json
import re
from collections.abc import Iterator
from datetime import datetime
from importlib.metadata import version
from typing import Any, cast

from ledger_crawl import (
    TRANSIENT_ERRORS,
    CrawlContext,
    CrawlerMeta,
    FetchedDocument,
    RateLimit,
    ReductionError,
)

from ledger_crawler_csaf.providers import PROVIDERS
from ledger_crawler_csaf.reduce import CSAF_FACTS

# A document path in changes.csv: relative, ending in .json, no parent segments.
DOCUMENT_PATH = re.compile(r"^(?!.*\.\.)[A-Za-z0-9._/-]+\.json$")
# More failures than this, and more than successes, means the provider is down, not one file.
MAX_FAILURES = 20
NOTICE = (
    "Vendor advisories: facts (IDs, dates, CVEs, scores) from each vendor's CSAF documents, "
    "which remain the vendor's copyright. Each record links to its document."
)


class UnsupportedDistributionError(ValueError):
    """A provider offers no directory distribution (ROLIE feeds are not supported yet)."""


def directory_urls(provider_metadata: bytes) -> list[str]:
    """The directory distributions a ``provider-metadata.json`` lists, each ending in ``/``."""
    data = cast(dict[str, Any], json.loads(provider_metadata))
    urls: list[str] = []
    for dist in cast(list[Any], data.get("distributions") or []):
        url = cast(dict[str, Any], dist).get("directory_url") if isinstance(dist, dict) else None
        if isinstance(url, str) and url:
            urls.append(url if url.endswith("/") else f"{url}/")
    if not urls:
        raise UnsupportedDistributionError("no directory_url in provider-metadata.json")
    return urls


def changed_documents(changes_csv: bytes) -> list[tuple[str, datetime]]:
    """``(path, changed)`` for each row of a directory's ``changes.csv``."""
    rows: list[tuple[str, datetime]] = []
    for row in csv.reader(io.StringIO(changes_csv.decode("utf-8"))):
        if not row:
            continue
        if len(row) != 2 or not DOCUMENT_PATH.match(row[0]):
            raise ValueError(f"unexpected changes.csv row: {row!r}")
        rows.append((row[0], datetime.fromisoformat(row[1])))
    return rows


class CsafCrawler:
    meta = CrawlerMeta(
        id="csaf",
        version=version("ledger-crawler-csaf"),
        description=(
            "Vendor security advisories in CSAF 2.0: advisory IDs, release dates, the CVEs "
            "they cover, and the vendor's CVSS scores. Never the advisory text (ADR 0009)."
        ),
        schedule="15 23 * * *",
        rate_limit=RateLimit(requests=1, per_seconds=1),
        license="LicenseRef-Vendor-CSAF-Facts",
        attribution=NOTICE,
        allowed_hosts=tuple(sorted({p.host for p in PROVIDERS})),
        content_types=("application/json", "text/csv", "text/plain"),
        max_bytes=8 * 1024 * 1024,
        retries=2,
    )

    def fetch(self, ctx: CrawlContext) -> Iterator[FetchedDocument]:
        for provider in PROVIDERS:
            metadata = ctx.get(provider.metadata_url)
            yield metadata
            for directory in directory_urls(metadata.body):
                listing = ctx.get(f"{directory}changes.csv")
                yield listing
                yield from self._documents(ctx, directory, changed_documents(listing.body))

    def _documents(
        self, ctx: CrawlContext, directory: str, changes: list[tuple[str, datetime]]
    ) -> Iterator[FetchedDocument]:
        fetched = failed = 0
        for path, changed in changes:
            url = f"{directory}{path}"
            new_since = ctx.last_success is not None and changed >= ctx.last_success
            if ctx.seen(url) and not new_since:
                continue
            try:
                doc = ctx.get(url, keep=CSAF_FACTS)
            except (*TRANSIENT_ERRORS, ReductionError) as exc:
                # One unreadable or failing document must not stop the rest; it is reported,
                # and retried on the next run because nothing was stored for it.
                ctx.skip(url, exc)
                failed += 1
                if failed > MAX_FAILURES and failed > fetched:
                    raise RuntimeError(f"{failed} documents failed under {directory}") from exc
                continue
            fetched += 1
            yield doc
