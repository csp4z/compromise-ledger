# Architecture

*For an introduction with diagrams and no jargon, see the [visual tour](OVERVIEW.md).*

This page describes what runs today, layer by layer, and then what is [planned](#planned-components).
The reasons behind each choice are in the [decision records](adr/).

```mermaid
flowchart LR
    accTitle: Data flow
    accDescr: Crawlers store raw documents in bronze, parsers turn them into silver records, and SQL builds gold tables after corrections. Exports made from gold feed the API, the TAXII feed and the website.

    SRC["Public sources"] --> CR["Crawlers"] --> B[("Bronze<br/>raw documents")]
    B --> PA["Parsers"] --> S[("Silver<br/>STIX-aligned records")]
    S --> SQL["DuckDB SQL"] --> G[("Gold<br/>published tables")]
    SEED["Seeds and<br/>corrections"] --> SQL
    G --> EX["Exports<br/>Parquet · CSV · JSON · STIX"]
    EX --> API["API and TAXII feed"]
    EX --> WEB["Website"]
```

**The lakehouse is the source of truth.** Everything to the right of bronze can be rebuilt from it.
The one exception is the record of which STIX versions were published
([ADR 0010](adr/0010-published-stix-versions.md)), which the nightly backup covers.

## Ingestion

- **One package per source.** A crawler fetches documents and a parser turns one stored document into
  records. Both register through Python entry points, so adding a source changes no existing code.
  The guide is [crawlers/README.md](../crawlers/README.md).
- **Crawling and parsing are separate,** so a parser fix is replayed from bronze without fetching again.
- **Crawlers never read the lakehouse.** A source that depends on another declares what it needs
  (`inputs`) and what must run first (`after`); the runner supplies the data and works out the order.
- **The SDK enforces the rules:** rate limits, robots.txt, an allowlist of hosts and content types,
  size caps, and the User-Agent.
- **No Scrapy:** it wants to own the crawl loop, while a plugin here is one small function.

## Storage

- **Raw documents** are stored by content hash (`raw/{source}/{hash[:2]}/{hash}`), so identical fetches
  are kept once. Documents whose text may not be kept are reduced to their facts first
  ([ADR 0009](adr/0009-keep-extracted-facts-for-copyrighted-documents.md)).
- **Tables** are Apache Iceberg, written with PyIceberg, with a SQLite catalog that allows one writer
  at a time ([ADR 0003](adr/0003-iceberg-with-sql-catalog.md)). Bronze, silver, and ops keep 7 days of
  history ([ADR 0006](adr/0006-snapshot-retention.md)); gold keeps none.
- **Silver records** follow STIX 2.1 names, vocabularies, and relationships in flat columns, with
  deterministic IDs, so re-running a pipeline changes nothing
  ([ADR 0004](adr/0004-stix-aligned-columnar-model.md)). The models are in
  [schemas/README.md](../schemas/README.md).
- Files live on local disk. S3-compatible storage has an interface but no implementation yet.

## Enrichment

- **Name matching** maps vendor and company names to one entity, using a curated alias table and
  explainable rules measured on labelled names. It never guesses between two candidates, and names it
  can't match are published. Probabilistic matching was tried and did worse
  ([ADR 0008](adr/0008-rule-based-name-grouping-before-probabilistic-linkage.md)).
- **Reference joins** add severity (NVD, CVE List), CISA's SSVC assessment, and the EPSS score from
  before the listing to each KEV entry.
- **Confidence** is set by source ([DATA_POLICY.md](DATA_POLICY.md#confidence-scores)).

## Publishing

- **Gold tables** are one DuckDB SQL file each, built after corrections are applied
  ([rules](../pipelines/sql/gold/README.md)).
- **Exports** are Parquet, CSV, and JSON for every gold table, plus a
  [STIX 2.1 bundle](STIX.md). `datasets.json` lists each file's row count, SHA-256, schema version,
  license, and sources, with how old each source's last good crawl may get.
- **The API** (FastAPI, read-only) serves the exports, with OpenAPI docs, and the
  [TAXII 2.1 feed](STIX.md#taxii-21-feed).
- **The website** (SvelteKit, Observable Plot) is prerendered from the exports, so no Node process runs
  in production ([ADR 0005](adr/0005-sveltekit-static-frontend.md)).
- **Caddy** serves the site and the API over HTTPS.

The API and the site read only the exports, never the lakehouse.

## Orchestration and monitoring

- **Dagster** runs the daily pipeline: one asset per source, then name resolution, exports, the site,
  maintenance, backup, and health checks ([ADR 0007](adr/0007-dagster-trigger-after-declared-source-order.md)).
  A failing step doesn't stop the rest, which carry on with the last good data. Each step is the same
  function the `ledger` command calls, and the command works without Dagster.
- **Health checks** (`ledger check`) fail a source that returned nothing, skipped items, went stale, or
  yielded less than half its previous records. Failures go to ntfy and, if configured, a GitHub issue.
  healthchecks.io raises the alarm if the run never happens.
- **The status page** (`/status`) shows each source's latest and last good crawl, from
  `gold.source_status`. It never shows error text. Ages are worked out in the reader's browser, so
  the page also says when the daily job itself has stopped.
- **The corrections page** (`/corrections`) says how to request a change and lists the changes made,
  from `gold.corrections_log`.

## Deployment and supply chain

- **Docker Compose** runs the stack on a laptop or one server, as non-root containers with memory
  limits ([SELF_HOSTING.md](SELF_HOSTING.md)).
- **CI** runs lint, type checks, tests, secret scanning (gitleaks), vulnerability scanning (Trivy), and
  OpenSSF Scorecard. Actions are pinned by commit, and dependencies must be at least 14 days old.
- **Signed images:** every push to `main` builds `api`, `job`, and `caddy` for amd64 and arm64, signs
  them with cosign through the workflow's own identity, and attaches an SBOM and SLSA provenance.
  `make deploy` refuses an image whose signature doesn't name that workflow.
- **Secrets** are kept in the server's `.env`, never in Git. One that has to be shared is encrypted with
  SOPS and age.

## Planned components

None of these run today. Phase 2 components wait for the trigger in
[ADR 0002](adr/0002-small-stack-and-component-triggers.md); later ones arrive with their
[phase](ROADMAP.md). Backends are chosen by [runtime profile](DEVELOPMENT.md#runtime-profiles).

| Component | What it would add | Earliest phase |
|---|---|---|
| Lakekeeper | A REST catalog, for several writers or engines | 2 |
| ClickHouse | Faster queries under load than DuckDB | 2 |
| NATS JetStream | Events between stages, sooner than the daily schedule; today the bronze table is the log | 2 |
| GraphQL (Strawberry) | Relationship queries that REST handles awkwardly | 2 |
| Local LLM extraction (Ollama, vLLM) | Facts from free text, through an OpenAI-compatible endpoint. Needs a labelled evaluation set first, and records the model and prompt version as provenance | 2 |
| OpenSearch | Full-text and faceted search beyond DuckDB's | 2 |
| Tor runner | Leak-site listings, from a container isolated from the rest | 3 |
| OpenBao | A secrets server, once there are enough secrets to need one | 3 |
| OpenTelemetry, Prometheus, Grafana, Loki | Traces, metrics, and central logs | 3 |
| Kafka and Apicurio | An event log and schema registry for the `full` profile | 4 |
| Kubernetes, Helm, Argo CD, OpenTofu | The same deployment on a laptop, a server, or AWS | 4 |
| Graph store (NebulaGraph) | Path queries, such as which incidents trace back to a vendor's flaws | 4, optional |
