"""Reductions: projections applied to a fetched body before it is stored (ADR 0009).

For sources whose documents mix facts with copyrighted text, such as vendor advisories. The
crawl context hands the body to the reduction and stores only its output, so the text is never
written anywhere, bronze and backups included. A reduction keeps an allowlist of fields; it is
not a parser, and the parser still reads the stored (reduced) document.
"""

from collections.abc import Callable
from dataclasses import dataclass

from ledger_crawl.errors import CrawlError


class ReductionError(CrawlError):
    """A body could not be reduced (malformed, or missing a field the reduction requires).

    Nothing is stored for it. A crawler may skip the item (``CrawlContext.skip``): unlike other
    policy failures, a document that can't be reduced today won't reduce on a later run either,
    so failing the whole source would only repeat.
    """


@dataclass(frozen=True, slots=True)
class Reduction:
    """A named, versioned projection: ``apply`` maps the served body to the body to store.

    ``id`` is ``name/version`` and is recorded on the bronze row (``RawDocument.reduced_by``).
    Bump the version whenever ``apply`` keeps different fields. ``apply`` must be deterministic
    (same input, same bytes), so the stored document stays content-addressed, and should raise
    :class:`ReductionError` for input it can't reduce. ``content_type`` is that of its output.
    """

    id: str
    apply: Callable[[bytes], bytes]
    content_type: str = "application/json"
