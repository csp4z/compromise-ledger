# Roadmap

The project is built in phases. Each ends with something public and a **gate**: criteria that must
be met before the next phase starts. If a phase runs long, its scope is cut rather than the next
one started early. Components arrive only when a real need appears
([ADR 0002](adr/0002-small-stack-and-component-triggers.md)).

| Phase | Goal | Status |
|---|---|---|
| [1. Launch](#phase-1--launch) | Real data, a public dashboard, downloadable files | Done 2026-11-12 |
| [2. Depth](#phase-2--depth) | Better data quality, richer exploration | Done 2026-12-10 |
| [3. Credibility](#phase-3--credibility) | Work with threat-intelligence tools; a hardened supply chain | **Current**: 2 of 3 gate checks met |
| [4. Scale](#phase-4--scale-and-portability) | Portable Kubernetes deployment, advanced exploration | Planned |

## Phase 3 — Credibility

Steps are done in this order:

1. **Published, signed images.** Done. Every commit on `main` publishes signed images for amd64 and
   arm64 with an SBOM and SLSA provenance ([how to verify](../README.md#verify-the-images)), and the
   server runs only images whose signature checks out.
2. **STIX 2.1 bundle.** Done: [STIX.md](STIX.md).
3. **TAXII 2.1 feed.** Done: [how to subscribe](STIX.md#taxii-21-feed). Tested with OpenCTI, including
   changed and withdrawn records ([ADR 0010](adr/0010-published-stix-versions.md)).
4. **Public status page.** Done. Crawler freshness from `ops.crawl_runs`, prerendered with the site.
   Prometheus, Grafana, and Loki wait for a need this page and the alerts can't meet.
5. **Corrections anyone can request.** Done. The site's [corrections page](https://cl.kuricove.com/corrections)
   offers email as well as GitHub and lists every change made.
6. **Leak-site crawlers.** A Tor runner in its own container and network, reading listing pages
   only, with post URLs stored as hashes and every record `claimed` ([DATA_POLICY.md](DATA_POLICY.md)).
   Can't start until the corrections process has handled a real request; none has arrived yet.
   Needs an ADR for the runner and an assessment of each source.

OpenBao is left out until there are enough secrets to need a server for them.

**Gate**

- [x] TAXII feed consumed by OpenCTI or MISP (OpenCTI 7.261124.0, 2026-12-10).
- [x] Signed images and SBOMs verifiable from the README (2026-12-10).
- [ ] Leak-site crawlers fetch listing pages only, with tests proving file links are never followed.

## Phase 4 — Scale and portability

- Helm charts for every service, deployed with Argo CD.
- OpenTofu modules for a temporary AWS `full` environment, with automatic teardown and a budget alert.
- Kafka (Strimzi), the Apicurio schema registry, and OpenSearch in the `full` profile.
- Optionally, a graph store and relationship explorer.
- An automated weekly trend report.

**Gate**

- [ ] The `full` environment deploys and tears down from one command or workflow.
- [ ] The same Helm charts run on local k3d, a single server, and AWS.

## Waiting for a trigger

These were considered and set aside. Each starts when its condition is met.

| Item | Waits for |
|---|---|
| Naming organizations from breach notices | The Attorney General's office confirming reuse terms, then a decision recorded in [DATA_POLICY.md](DATA_POLICY.md) |
| More CSAF providers | Permission from Fortinet or Trend Micro, or more security vendors publishing CSAF. A [survey of all curated vendors](research/2026-12-10-csaf-provider-survey.md) found too few whose terms clearly allow collection |
| Status transitions (`claimed` → `reported` → `confirmed`) | The first source that isn't `confirmed` |
| Confidence that counts corroborating sources | Not scheduled. Scores are set by source today |
| LLM extraction from articles | A free-text source, and a labelled evaluation set |
| Incidents by sector (SEC industry codes) | Silver tables that can hold more than one row per organization |
| CWE names | A seed file built from MITRE's download; the CWE API can't be crawled under our robots.txt rule |
| ClickHouse, NATS, Lakekeeper, GraphQL | Their triggers in [ADR 0002](adr/0002-small-stack-and-component-triggers.md) |

**Dropped or rejected**

- **In-browser SQL (DuckDB-WASM):** the data is about 1 MB and fully downloadable, so it would add a
  large download for little gain.
- **HHS breach portal:** no stable structured download, and it names many individual practitioners.
- **CISA's Secure by Design pledge list:** it has no signing dates.

## Phase 2 — Depth

Closed 2026-12-10. Steps, in the order built:

1. **Provenance on every published row**, enforced by a test, and a rehearsed restore from backup.
2. **Third-party incidents:** incidents that happened at a supplier are marked, from a
   [curated list](../data/seeds/README.md#third_party_incidentscsv).
3. **More sources:** the CVE List with CISA's SSVC, EPSS scores from the day before listing, and
   Washington State breach notices.
4. **Name matching** across sources by explainable rules
   ([measurement](../tests/entity-resolution/README.md),
   [ADR 0008](adr/0008-rule-based-name-grouping-before-probabilistic-linkage.md)).
5. **Vendor and organization profile pages.**
6. **Vendor advisories (CSAF):** Palo Alto Networks, facts only
   ([ADR 0009](adr/0009-keep-extracted-facts-for-copyrighted-documents.md)).

Dagster replaced the command-line scheduler along the way
([ADR 0007](adr/0007-dagster-trigger-after-declared-source-order.md)).

**Gate**

- [x] Name matching has a precision of at least 0.98 and beats the alias table's recall on a frozen,
  labelled set. (Precision 1.000; recall 0.890 against 0.671, and 0.976 with the current aliases.)
- [x] Every published fact carries its source, crawl time, and confidence.
- [x] Crawler failures are detected within 24 hours, per source and for the job itself. (Verified
  2026-10-28 by making a step fail.)

## Phase 1 — Launch

Closed 2026-11-12. It shipped in two parts:

- **1a, security vendors' own products in CISA KEV:** the crawler SDK, KEV and NVD crawlers, the
  Iceberg lakehouse, exports with a checksummed manifest, the read-only API, the dashboard, health
  checks with alerts, off-server backups, and the corrections process.
- **1b, organizations attacked:** SEC 8-K filings (Items 1.05 and 8.01), grouped into incidents on a
  timeline page.

**Gate**

- [x] Public site live with a trend chart worth sharing.
- [x] Daily runs for two weeks without manual intervention (2026-10-29 to 2026-11-12).
- [x] Data downloadable, with checksums that match the manifest.
- [x] A fresh clone reaches a running stack in under 10 minutes.
- [x] Corrections contact published, and docs accurate for a new reader.
