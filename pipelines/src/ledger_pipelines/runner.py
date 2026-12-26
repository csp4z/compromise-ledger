"""Runs one crawl or parse for a source and records it in ``ops.crawl_runs``.

Pipeline steps are plain functions so Dagster can wrap them later (ADR 0002).
"""

from collections import defaultdict
from collections.abc import Callable, Mapping
from datetime import UTC, datetime

import httpx
import pyarrow as pa
from ledger_crawl import CrawlContext, Crawler, ParseContext, Parser
from ledger_crawl.registry import discover_crawlers, discover_parsers
from ledger_schemas import (
    Correction,
    CrawlRun,
    EntityLink,
    ProductMention,
    Provenance,
    RawDocument,
    StixVersion,
)
from ledger_schemas.base import DomainObject
from ledger_schemas.ops import RunKind
from ledger_schemas.types import NameKind
from pydantic import BaseModel

from ledger_pipelines import __version__
from ledger_pipelines.blobs import BlobStore, open_blob_store
from ledger_pipelines.checks import Problem, check
from ledger_pipelines.config import Settings
from ledger_pipelines.corrections import apply_corrections, load_corrections, suppressed_filings
from ledger_pipelines.entities import EntityIndex, link_names
from ledger_pipelines.export import ExportTable, Source, export, verify
from ledger_pipelines.gold import build_gold, gold_files
from ledger_pipelines.inputs import crawl_inputs, crawl_order
from ledger_pipelines.lakehouse import PARSER_TABLES, TABLES, Lakehouse
from ledger_pipelines.resolve import (
    RESOLVER_ID,
    RESOLVER_VERSION,
    SEEDS_CONFIDENCE,
    SEEDS_LICENSE,
    SEEDS_URL,
    Seeds,
    load_seeds,
    resolve,
)
from ledger_pipelines.stix import build_objects
from ledger_pipelines.stix_versions import publish
from ledger_pipelines.third_party import FILE_NAME as THIRD_PARTY_FILE
from ledger_pipelines.third_party import load_third_party

MAX_ERROR_CHARS = 2000


class UnknownSourceError(LookupError):
    pass


def _utcnow() -> datetime:
    return datetime.now(UTC)


def describe(run: CrawlRun) -> str:
    """One log line for a finished run."""
    seconds = (run.finished_at - run.started_at).total_seconds()
    line = (
        f"{run.kind} {run.source_id}: {run.status} in {seconds:.1f}s, "
        f"{run.documents} document(s), {run.records} record(s)"
    )
    return line if run.error is None else f"{line}\n  {run.error}"


def _describe(exc: BaseException) -> str:
    return f"{type(exc).__name__}: {exc}"[:MAX_ERROR_CHARS]


def _describe_skipped(skipped: list[str]) -> str:
    return f"skipped {len(skipped)}: {'; '.join(skipped)}"[:MAX_ERROR_CHARS]


class Runner:
    def __init__(
        self,
        settings: Settings,
        *,
        lake: Lakehouse | None = None,
        blobs: BlobStore | None = None,
        crawlers: Mapping[str, Crawler] | None = None,
        parsers: Mapping[str, Parser] | None = None,
        transport: httpx.BaseTransport | None = None,
        clock: Callable[[], datetime] = _utcnow,
        progress: Callable[[str], None] = lambda _: None,
    ) -> None:
        self.settings = settings
        self.lake = lake or Lakehouse(settings)
        self.blobs = blobs or open_blob_store(settings)
        self.crawlers = crawlers if crawlers is not None else discover_crawlers()
        self.parsers = parsers if parsers is not None else discover_parsers()
        self._transport = transport
        self._clock = clock
        self._progress = progress

    def _crawler(self, source_id: str) -> Crawler:
        try:
            return self.crawlers[source_id]
        except KeyError:
            raise UnknownSourceError(f"no clearnet crawler named {source_id!r}") from None

    def _parser(self, source_id: str) -> Parser:
        matches = [p for p in self.parsers.values() if p.meta.source_id == source_id]
        if len(matches) != 1:
            raise UnknownSourceError(f"expected one parser for {source_id!r}, found {len(matches)}")
        return matches[0]

    def _record(
        self,
        kind: RunKind,
        source_id: str,
        version: str,
        started: datetime,
        *,
        documents: int,
        records: int = 0,
        error: str | None = None,
        partial: bool = False,
    ) -> CrawlRun:
        run = CrawlRun(
            run_id=f"{kind}:{source_id}:{started:%Y%m%dT%H%M%S.%fZ}",
            kind=kind,
            source_id=source_id,
            plugin_version=version,
            started_at=started,
            finished_at=self._clock(),
            status="failed" if error and not partial else "partial" if partial else "succeeded",
            documents=documents,
            records=records,
            error=error,
        )
        self.lake.append("ops.crawl_runs", [run])
        self._progress(describe(run))
        return run

    def _start(self, kind: RunKind, source_id: str) -> datetime:
        self._progress(f"{kind} {source_id}: started")
        return self._clock()

    def crawl(self, source_id: str) -> CrawlRun:
        """Fetch documents, store each body as a blob, then append their bronze rows."""
        crawler = self._crawler(source_id)
        previous = self.lake.last_successful_run("crawl", source_id)
        started = self._start("crawl", source_id)
        fetched: list[RawDocument] = []
        error = None
        skipped: list[str] = []
        try:
            # Inside the try: unreadable seeds fail this run, not the whole job.
            with CrawlContext(
                crawler.meta,
                contact=self.settings.crawler_contact,
                last_success=previous.started_at if previous else None,
                inputs=crawl_inputs(crawler, self.settings, self.lake),
                seen_urls=self.lake.fetched_urls(source_id),
                transport=self._transport,
            ) as ctx:
                skipped = ctx.skipped
                for doc in crawler.fetch(ctx):
                    # Blob first, so a bronze row never points at a missing body.
                    self.blobs.put(doc.raw.blob_key, doc.body)
                    fetched.append(doc.raw)
        except Exception as exc:
            error = _describe(exc)
        # Documents fetched before a failure are real and kept.
        self.lake.append("bronze.raw_documents", fetched)
        partial = error is None and bool(skipped)
        if partial:
            error = _describe_skipped(skipped)
        return self._record(
            "crawl",
            source_id,
            crawler.meta.version,
            started,
            documents=len(fetched),
            error=error,
            partial=partial,
        )

    def parse(self, source_id: str) -> CrawlRun:
        """Parse the source's raw documents and replace the parser's silver rows.

        A snapshot parser reads only the latest document, which holds the whole source, so
        rows for entries the source dropped disappear. An incremental parser reads every
        document oldest first, and the newest record for each ID wins. Rebuilding from all of
        bronze keeps this idempotent; it becomes a true upsert once a source is too large
        to re-read daily. Nothing is written unless every document parses.
        """
        parser = self._parser(source_id)
        crawler = self._crawler(source_id)
        started = self._start("parse", source_id)
        try:
            documents = self.lake.raw_documents(source_id)
            if not documents:
                raise LookupError(f"no raw documents for {source_id!r}; run a crawl first")
            if parser.meta.mode == "snapshot":
                documents = documents[-1:]
            newest: dict[tuple[str, str], BaseModel] = {}
            for raw in documents:
                ctx = ParseContext(parser=parser.meta, raw=raw, license=crawler.meta.license)
                for record in parser.parse(self.blobs.get(raw.blob_key), ctx):
                    table = self._route(record, parser, raw)
                    if not isinstance(record, DomainObject):
                        raise TypeError(f"{type(record).__name__} has no deterministic ID")
                    newest[(table, record.id)] = record
        except Exception as exc:
            return self._record(
                "parse", source_id, parser.meta.version, started, documents=0, error=_describe(exc)
            )
        by_table: dict[str, list[BaseModel]] = defaultdict(list)
        for (table, _), record in newest.items():
            by_table[table].append(record)
        for name in PARSER_TABLES.values():
            if by_table.get(name) or self.lake.exists(name):
                self.lake.replace_source(name, parser.meta.id, by_table.get(name, []))
        return self._record(
            "parse",
            source_id,
            parser.meta.version,
            started,
            documents=len(documents),
            records=len(newest),
        )

    def resolve(self) -> CrawlRun:
        """Rebuild vendors, products, and relationships from all mentions and the seeds, and
        link the names other sources use (CNAs, SEC filers, third parties) to vendors and
        organizations (``entities.py``)."""
        started = self._start("resolve", RESOLVER_ID)
        try:
            seeds = load_seeds(self.settings.seeds_dir)
            mentions = []
            if self.lake.exists("silver.product_mentions"):
                table = self.lake.table("silver.product_mentions")
                mentions = [
                    ProductMention.model_validate(row)
                    for row in table.scan().to_arrow().to_pylist()
                ]
            result = resolve(mentions, seeds, built_at=started)
            links = self._link_entities(seeds, started)
        except Exception as exc:
            return self._record(
                "resolve",
                RESOLVER_ID,
                RESOLVER_VERSION,
                started,
                documents=0,
                error=_describe(exc),
            )
        self.lake.replace_source("silver.vendors", RESOLVER_ID, result.vendors)
        self.lake.replace_source("silver.products", RESOLVER_ID, result.products)
        self.lake.replace_source("silver.relationships", RESOLVER_ID, result.relationships)
        self.lake.replace_all("ops.unresolved_vendor_names", result.unresolved)
        self.lake.replace_all("silver.entity_links", links)
        return self._record(
            "resolve",
            RESOLVER_ID,
            RESOLVER_VERSION,
            started,
            documents=len(mentions),
            records=len(result.vendors)
            + len(result.products)
            + len(result.relationships)
            + len(links),
        )

    def _link_entities(self, seeds: Seeds, built_at: datetime) -> list[EntityLink]:
        organizations = self.lake.read("silver.organizations").select(["sec_cik", "name"])
        orgs = [(r["sec_cik"], r["name"]) for r in organizations.to_pylist()]
        assigners = self.lake.read("silver.vulnerabilities").column("cve_assigner").to_pylist()
        notices = self.lake.read("silver.breach_notices")
        notifiers = notices.column("organization_name").to_pylist()
        # The curated third-party list is optional here; the gold build requires it.
        path = self.settings.seeds_dir / THIRD_PARTY_FILE
        third_parties = load_third_party(path, loaded_at=built_at) if path.exists() else []
        names: list[tuple[NameKind, str]] = [
            *(("cna", a) for a in assigners if a),
            *(("sec", name) for _, name in orgs),
            *(("third-party", t.third_party) for t in third_parties if t.third_party),
            # Notifier names stay in silver: gold publishes only counts from them.
            *(("breach-notice", n) for n in notifiers if n),
        ]
        provenance = Provenance(
            source_url=SEEDS_URL,
            raw_document_id=seeds.digest,
            crawled_at=built_at,
            parser_id=RESOLVER_ID,
            parser_version=RESOLVER_VERSION,
            confidence=SEEDS_CONFIDENCE,
            license=SEEDS_LICENSE,
        )
        return link_names(EntityIndex(seeds, orgs), names, provenance)

    def build_gold(self) -> CrawlRun:
        """Load the curated files, apply corrections to silver, then rebuild every gold table."""
        started = self._start("build", "gold")
        try:
            # The committed files are the record of decisions; the tables mirror them.
            self.lake.replace_all(
                "silver.corrections", load_corrections(self.settings.corrections_file)
            )
            self.lake.replace_all(
                "silver.third_party_incidents",
                load_third_party(self.settings.seeds_dir / THIRD_PARTY_FILE, loaded_at=started),
            )
            silver = {name: self.lake.read(name) for name in TABLES if name.startswith("silver.")}
            log = silver.pop("silver.corrections")
            corrections = [Correction.model_validate(row) for row in log.to_pylist()]
            inputs = apply_corrections(silver, corrections)
            # For the public changelog and the dispute marks, never applied twice.
            inputs["silver.corrections"] = log
            inputs["ops.unresolved_vendor_names"] = self.lake.read("ops.unresolved_vendor_names")
            inputs["ops.crawl_runs"] = self._public_runs()
            gold = build_gold(inputs)
            for name, table in gold.items():
                self.lake.write_gold(name, table)
        except Exception as exc:
            return self._record(
                "build", "gold", __version__, started, documents=0, error=_describe(exc)
            )
        return self._record(
            "build",
            "gold",
            __version__,
            started,
            documents=len(corrections),
            records=sum(t.num_rows for t in gold.values()),
        )

    def _public_runs(self) -> pa.Table:
        """Run history for gold: sources that still have a crawler, without the error text.

        Errors are free-form exception messages, so they are dropped here, before any SQL file
        could publish them.
        """
        runs = self.lake.read("ops.crawl_runs").drop_columns(["error"])
        known = [source in self.crawlers for source in runs.column("source_id").to_pylist()]
        return runs.filter(pa.array(known, type=pa.bool_()))

    def export(self) -> CrawlRun:
        """Rebuild gold (so corrections are always applied), then write the export files."""
        build = self.build_gold()
        started = self._start("export", "export")
        if build.status == "failed":
            error = f"gold build failed: {build.error}"
            return self._record("export", "export", __version__, started, documents=0, error=error)
        try:
            tables = []
            for name, _ in gold_files():
                table = self.lake.catalog.load_table(f"gold.{name}")
                snapshot = table.current_snapshot()
                tables.append(
                    ExportTable(
                        name=name,
                        table=table.scan().to_arrow(),
                        snapshot_id=snapshot.snapshot_id if snapshot else None,
                    )
                )
            manifest = export(
                tables,
                self._sources(),
                self.settings.exports_dir,
                generated_at=started,
                stix=self._publish_stix(tables, started),
            )
            problems = verify(self.settings.exports_dir)
            if problems:
                raise ValueError("; ".join(problems))
        except Exception as exc:
            return self._record(
                "export", "export", __version__, started, documents=0, error=_describe(exc)
            )
        return self._record(
            "export",
            "export",
            __version__,
            started,
            documents=len(manifest["files"]),
            records=sum(t.table.num_rows for t in tables),
        )

    def _publish_stix(self, tables: list[ExportTable], at: datetime) -> list[StixVersion]:
        """Give changed STIX objects a new version, and remember what is published (ADR 0010).

        Saved before the files are written. If writing then fails, the next export publishes the
        same versions: nobody has seen them, so their dates are still right.
        """
        previous = self.lake.read("ops.stix_versions").to_pylist()
        log = self.lake.read("silver.corrections").to_pylist()
        versions = publish(
            build_objects({t.name: t.table for t in tables}),
            [StixVersion.model_validate(row) for row in previous],
            suppressed=[row["target_id"] for row in log if row["action"] == "suppress"],
            at=at,
        )
        self.lake.replace_all("ops.stix_versions", versions)
        return versions

    def correction_targets(self) -> list[tuple[Correction, list[str]]]:
        """Each correction in the file, with the silver tables that hold its target."""
        corrections = load_corrections(self.settings.corrections_file)
        ids = {
            name: set(self.lake.read(name).column("id").to_pylist())
            for name in TABLES
            if name.startswith("silver.") and name != "silver.corrections"
        }
        # Breach notices are published only as counts, so they have nothing to mark as disputed.
        markable = ("silver.incidents", "silver.vulnerabilities")
        return [
            (
                c,
                [
                    name
                    for name, found in ids.items()
                    if c.target_id in found and (c.action != "dispute" or name in markable)
                ],
            )
            for c in corrections
        ]

    def suppressed_filings(self) -> dict[str, list[str]]:
        """The SEC filings each suppression in the file removes, by correction ID."""
        names = ("silver.incidents", "silver.organizations", "silver.third_party_incidents")
        return suppressed_filings(
            {name: self.lake.read(name) for name in names},
            load_corrections(self.settings.corrections_file),
        )

    def check(self) -> list[Problem]:
        return check(self.lake.runs(), self.crawlers, now=self._clock())

    def run_daily(self) -> tuple[list[CrawlRun], list[Problem]]:
        """Crawl and parse every clearnet source, then resolve, export, and check.

        Sources run in ``crawl_order``: one that queries by another's records (the CVEs in
        KEV) runs after it. A failing source doesn't stop the others, and later steps still
        run, so a dependent source queries by the last good data, the export keeps the last
        good data for the failed one, and the check reports what broke.
        """
        runs: list[CrawlRun] = []
        for source_id in crawl_order(self.crawlers):
            crawl = self.crawl(source_id)
            runs.append(crawl)
            if crawl.status != "failed" and crawl.documents:
                runs.append(self.parse(source_id))
        runs.append(self.resolve())
        runs.append(self.export())
        return runs, self.check()

    def _sources(self) -> list[Source]:
        crawled = set(self.lake.read("bronze.raw_documents").column("source_id").to_pylist())
        sources = [
            Source(
                id=c.meta.id,
                description=c.meta.description,
                license=c.meta.license,
                attribution=c.meta.attribution,
                max_age_hours=c.meta.max_age_hours,
            )
            for c in sorted(self.crawlers.values(), key=lambda c: c.meta.id)
            if c.meta.id in crawled
        ]
        seeds = "Curated vendor list and aliases (data/seeds/)"
        return [*sources, Source(id="vendor-seeds", description=seeds, license=SEEDS_LICENSE)]

    @staticmethod
    def _route(record: BaseModel, parser: Parser, raw: RawDocument) -> str:
        table = PARSER_TABLES.get(type(record))
        if table is None:
            raise TypeError(f"parser emitted {type(record).__name__}, which has no silver table")
        provenance = getattr(record, "provenance", None)
        # replace_source keys on parser_id, so a record attributed elsewhere would corrupt it.
        if provenance is None or provenance.parser_id != parser.meta.id:
            raise ValueError(f"{type(record).__name__} lacks provenance from {parser.meta.id!r}")
        if provenance.raw_document_id != raw.id:
            raise ValueError(f"{type(record).__name__} cites a different raw document")
        return table
