# Crawlers

Each source is its own package in this directory, built on the SDK in [`sdk/`](sdk/)
(`ledger-crawl`). A source package provides two plugins:

- a **crawler** that fetches documents, which the runner stores as content-addressed blobs and
  `bronze.raw_documents` rows;
- a **parser** that turns one stored document into silver records (`ledger_schemas` models).

Crawling and parsing are separate, so a parser fix is replayed from bronze without re-crawling.

## Writing a crawler

1. Create `crawlers/<source-id>/` as a uv workspace member, depending on `ledger-crawl`.
2. Declare a `CrawlerMeta`: ID, version, cron schedule (UTC; informational for now, since the
   daily job runs every source once), rate limit, upstream license
   (SPDX), the exact hosts it may contact, accepted content types, a size cap, and
   `max_age_hours`, after which health checks call the data stale (default 36). Optional:
   `retries` for flaky sources (see below), `attribution` for a notice the upstream terms
   require, which the export manifest carries, and `inputs` and `after` for a source that is
   queried by another source's records (see "Sources that depend on other data").
3. Implement `fetch(ctx)`, yielding `ctx.get(...)` results. Use `ctx.last_success` for incremental
   crawls. Don't parse here.
4. Declare a `ParserMeta` (ID, version, source ID, default confidence, `mode`) and implement
   `parse(body, ctx)`, attaching `ctx.provenance()` to every record. `mode="snapshot"` (the
   default) means each document is the whole source, and the latest one replaces all rows.
   `mode="incremental"` means documents carry changes: rows are rebuilt from every document,
   oldest first, and the newest record for each ID wins.
5. Register both in `pyproject.toml`; the entry point name must equal the plugin's `meta.id`:

   ```toml
   [project.entry-points."ledger.crawlers"]
   example = "ledger_crawler_example:ExampleCrawler"

   [project.entry-points."ledger.parsers"]
   example = "ledger_crawler_example:ExampleParser"
   ```

6. Record real responses in `fixtures/` and test both plugins offline with
   `ledger_crawl.testing.offline_context` and `Fixture`. Any request without a fixture fails the
   test.

## Sources that depend on other data

Some sources are fetched one item at a time, by something the lakehouse already knows: NVD's
counts once per curated vendor, the CVE List and EPSS once per CVE in KEV. A crawler never reads
the lakehouse. It declares what it needs, and the runner hands it over through the context:

| Declare | Read | What it is |
|---|---|---|
| `inputs=("cpe_vendors",)` | `ctx.cpe_vendors` | NVD CPE vendor names of the curated vendors (`data/seeds/`). |
| `inputs=("kev_cves",)` | `ctx.kev_cves` | Every CVE in KEV with the day CISA added it, from silver. |
| `after=("cisa-kev",)` | — | The daily job crawls and parses those sources first. `ledger sources` lists sources in run order. |
| — | `ctx.seen(url, params=...)` | Whether bronze already holds a document from that URL for this source. |

Reading an input that isn't declared raises an error, so the declarations stay complete. A new
kind of input is one field in `ledger_crawl.inputs` and one provider in
`ledger_pipelines.inputs`.

Use `ctx.seen` to skip what is already stored: the first crawl then resumes where it stopped
after a failure, and later crawls fetch only what is new. Four rules keep such a source healthy:

- **Never return nothing.** Health checks fail an empty crawl, so always fetch something:
  `epss` re-reads the newest listing date, and `cve-list` re-reads a twenty-eighth of its
  records each day, which also refreshes every record once every four weeks.
- **Don't let one item stop the rest.** A record the source will never serve (a 404) would fail
  every later run at the same point. Skip it, with a comment saying why.
- **Skip a failing item, and say so.** When one item fails after its retries (an HTTP error or a
  timeout: `ledger_crawl.TRANSIENT_ERRORS`), call `ctx.skip(item, exc)` and carry on. The run is
  recorded as `partial`, its documents are still parsed, the skipped items keep their last good
  data, and `ledger check` reports them. Raise instead when most items fail: then the source
  itself is down. `nvd-cve-counts` does this per vendor.
- **Give slow sources time.** They can wait longer for a response with `timeout_seconds` (default 30).

## Documents whose text may not be kept

Some documents mix facts with copyrighted text: a vendor advisory's IDs, dates, and CVEs are
facts, its prose is not (DATA_POLICY.md). For these, pass a `Reduction` to `ctx.get(url,
keep=...)`: a named, versioned (`name/version`), deterministic function from the served body to
an allowlist of its fields. Only its output is stored, its SHA-256 is the raw document ID, and
the bronze row records it in `reduced_by`, so the text is never written anywhere
([ADR 0009](../docs/adr/0009-keep-extracted-facts-for-copyrighted-documents.md)). The parser
reads the reduced document. A body the reduction can't handle raises `ReductionError`, which a
crawler may pass to `ctx.skip`. Bump the version whenever the reduction keeps different fields.

## What the SDK enforces

All network access goes through `CrawlContext`, so these hold for every crawler:

| Rule | How |
|---|---|
| Rate limit | Requests are spaced to `rate_limit`. |
| Identification | User-Agent `compromise-ledger/<version> (+<repo URL>; <contact>)`, or `Compromise Ledger <contact>` with `user_agent="name-email"` for sources that require that form (SEC EDGAR refuses any other). The contact defaults to the project's public address; override it with `CL_CRAWLER_CONTACT`. |
| robots.txt | Checked once per host. Per RFC 9309, a 4xx means no restrictions, and a 5xx or unreachable file means disallow everything. |
| Host allowlist | HTTPS only, to `allowed_hosts`, redirects included. A link off the allowlist can't be followed. |
| No file downloads | Only the declared `content_types` are accepted, and bodies over `max_bytes` are aborted mid-stream. |
| IDs | The raw document ID is the SHA-256 of the body (of the reduced body, with `keep`), computed by the SDK. |
| Copyrighted text | With `keep=Reduction(...)`, only the reduction's output is stored, and the bronze row names it. |
| Retries | Off unless `retries` is set. Then dropped or timed-out responses, 429, and 5xx are retried with backoff (10 s, 20 s, 40 s...). Policy failures (host, robots.txt, content type, size) never are. Failed connections are always retried twice. |
| Tor isolation | `discover_crawlers()` returns clearnet crawlers only; Tor crawlers load only when the isolated Tor runner asks for them. |

Errors (`ledger_crawl.errors`) propagate out of `fetch`, and the run is recorded as failed.
