# Roadmap

The project is built in phases. Each phase ends with something public and a **phase gate**: explicit criteria that must be met before starting the next phase. If a phase runs long, cut scope rather than start the next one early.

**Rule:** a component is added only when a real need requires it, not because it appears in [ARCHITECTURE.md](ARCHITECTURE.md). The needs that justify each component are listed in [ADR 0002](adr/0002-small-stack-and-component-triggers.md).

## Phase 1 — Lean MVP (target: ~4 weeks for 1a, ~7 weeks for 1b)

**Goal:** real data, a public dashboard, and downloadable files.

Phase 1 ships publicly twice, so the first release isn't held back by the slowest source.

### 1a — Security vendors' own products in KEV

The launch angle: CISA KEV and NVD are widely visualized, but rarely through the lens of *security vendors' own products* being exploited. That angle is this project's second goal.

**Deliverables**

- Monorepo scaffold: `/crawlers`, `/pipelines`, `/schemas`, `/api`, `/web`, `/deploy`, `/docs`.
- Crawler plugin interface (crawl and parse as separate plugins) with offline, fixture-based tests.
- Crawlers: CISA KEV and NVD (API 2.0, incremental).
- Initial STIX-aligned schema: Vendor, Product, Vulnerability, Relationship, Provenance, Correction.
- Curated security-vendor list and vendor alias table (`data/seeds/`), plus a published list of unresolved vendor names.
- Iceberg tables (bronze/silver/gold) with a local SQLite catalog; DuckDB for queries.
- Basic dedup and provenance on every record.
- Crawler health checks with alerts when a source returns nothing or yield drops sharply.
- Exports: Parquet, CSV, and JSON with a checksummed `datasets.json` manifest.
- FastAPI (read-only) with OpenAPI docs.
- Minimal web app: security-vendor KEV leaderboard and timeline, ransomware-use share, time from CVE publication to KEV addition, and download links.
- Data policy and corrections process published (see [DATA_POLICY.md](DATA_POLICY.md) and [CORRECTIONS.md](../CORRECTIONS.md)).
- Docker Compose for local and single-server runs (`lite` profile, with S3-compatible storage on the server; cut, see below: the server uses local disk).
- CI: lint, type checks, tests, gitleaks, Trivy scan, OpenSSF Scorecard, Renovate. Actions pinned by commit SHA.

**Progress (as of 2026-10-25, evening)**

Built:

- Crawler SDK (plugin contract, etiquette and data-policy enforcement, opt-in retries, snapshot and
  incremental parsers) with offline fixture tests.
- Crawlers: CISA KEV, and NVD limited to CVEs in KEV (`hasKev`). The full NVD set comes later.
- Schemas, deterministic IDs, and JSON Schema; the curated vendor list and aliases (283 vendors,
  20 security vendors by the primary-business rule); vendor resolution with the unresolved list.
- Lakehouse: Iceberg bronze/silver/gold on the SQLite catalog; DuckDB gold SQL; corrections applied
  before every gold build; Parquet/CSV/JSON exports with a checksummed `datasets.json`.
- `ledger run daily` and `ledger check`: health checks with ntfy, GitHub-issue, and
  healthchecks.io alerts. ntfy (what broke) and healthchecks.io (a dead-man's switch for a job
  that fails or never runs) are on for the server, and were verified on 2026-10-28 by making a
  step fail on purpose and recovering it (see SELF_HOSTING.md).
- Read-only FastAPI and the prerendered SvelteKit site (dashboard, data, method), both reading
  the gold exports only.
- Docker Compose `lite` stack: Caddy (HTTPS, unprivileged), the API, and the daily job, which also
  publishes the site atomically and writes backups (`ledger backup`); a run lock keeps writers
  from overlapping. [SELF_HOSTING.md](SELF_HOSTING.md) covers a Debian 13 server.
- **Live at <https://cl.kuricove.com/>** (2026-10-25), with the API at `/api` and downloads under
  `/files`. The daily job now runs on the server; the Mac schedule is retired.
- Dashboard wording reviewed (2026-10-28): KEV listing rather than "confirmed exploitation", the
  ransomware share marked as a lower bound over all entries, the time-to-KEV gap labeled
  indicative, chart notes for the backlog and partial months, and the leaderboard caveat on the
  page. Ivanti now counts as a security vendor (see `data/seeds/README.md`).

Still to do for 1a, in rough order:

1. ~~**Off-server backups:**~~ done 2026-11-11. Another machine pulls the newest nightly
   backup every day over SSH, with a key that can only fetch that file (see SELF_HOSTING.md).
   A restore was rehearsed on 2026-11-13 (see Phase 2, step 1).
2. ~~**Corrections:**~~ done and deployed 2026-10-28. Accepted requests are rows in
   `data/corrections/corrections.csv`, loaded before every gold build and checked with
   `ledger corrections`; the `corrections_log` download is the public changelog. Gold tables
   keep no history, so a removed record can't be reached through old snapshots.
3. **Small fixes:** ~~log 404s from Caddy below error level~~ (checked 2026-11-13: the
   `handle_errors` page already logs them at info), and add an `AAAA` record if the server has
   IPv6.
4. ~~**CVE denominator:**~~ built and deployed 2026-10-28. The `nvd-cve-counts`
   source counts each curated vendor's CVEs in NVD by CPE vendor name, and those of them in KEV
   (`gold.vendor_cve_counts`, `/api/v1/stats/cve-share`, a dashboard section). First local run:
   3.4% of security vendors' CVEs reached KEV, against 1.1% for the 20 other vendors with the
   most KEV entries. Caveat on the page: counts follow how each vendor assigns CVEs and how far
   NVD has assigned CPEs, and include platform matches for Microsoft, Apple, Google, and Linux.

The 7-day KEV and NVD refresh count ran on the server. Alerting was verified on 2026-10-28,
and the deploy that day included a manual run, so the count started with the scheduled run of
2026-10-29 (04:30 UTC). Every scheduled run from then through 2026-11-12 succeeded without
manual intervention, so Gate 1a closed on 2026-11-12. Item 3 is still open; it is not a gate criterion.

**Cut list if behind, in this order:** S3 storage on the server (stay on local disk) → FastAPI (ship static files and downloads only) → NVD (launch KEV-only).

**Gate 1a**

- [x] Public site live with at least one trend chart worth sharing. (<https://cl.kuricove.com/>, 2026-10-25)
- [x] Daily KEV and NVD refreshes ran for 7 consecutive days without manual intervention; alerting verified by breaking a fixture on purpose. (Scheduled runs 2026-10-29 to 2026-11-04, and every day since; alerting verified 2026-10-28.)
- [x] Data downloadable as Parquet and CSV; manifest checksums match the files. (Verified at each site build.)
- [x] A fresh clone reaches a running `lite` stack in under 10 minutes. (2026-10-25, locally: about 2 minutes to a running stack, and the site populated about 2 minutes later.)
- [x] Private corrections contact address published in [CORRECTIONS.md](../CORRECTIONS.md).

### 1b — Organizations attacked

**Deliverables**

- SEC 8-K crawler: Item 1.05 (material cybersecurity incidents) and, from the start, cyber
  incidents disclosed under Item 8.01, which most companies have used since SEC staff guidance in
  May 2024. 8.01 filings are found by text matching, so they carry lower confidence than 1.05.
  Counts describe filing behavior, not incident frequency. Requires the corrections entry path
  first, since this is the first data that names organizations.
- Organization and Incident schemas, with incident status (claimed, reported, confirmed) and a STIX extension definition for incidents.
- Incident timeline page.

**Progress (2026-10-28)**

Started before Gate 1a closes, at the maintainer's request. Deployed 2026-10-28:

- `sec-8k` crawler over EDGAR full-text search, into `silver.organizations` and
  `silver.incidents` (schema 0.7.0). Item 1.05 filings, and Item 8.01 filings found by
  disclosure phrases ("identified a cybersecurity incident", "detected unauthorized access",
  and similar) in the 8-K itself. Topic words were tried first and dropped: about 4 in 20 of
  their 8.01 matches were real disclosures, against about 16 in 20 for the phrases. 8.01
  coverage is therefore a lower bound. First backfill: 128 records from about 85 companies
  since 2023-12-18. Incidents from 8.01 filings keep the `confirmed` status for now (decided
  2026-11-01), as 1.05 incidents do; their lower confidence (75 against 90) records the difference.
  Hand check, 2026-11-12: all 35 incidents published from 8.01 filings alone (39 filings) are
  real disclosures by the company, so `confirmed` holds. Three are a vendor's breach that exposed
  the company's customer data (Phase 2: mark incidents that came through a third party). Filings
  before 2023-12-18 aren't collected, so an incident first reported earlier is dated by its first
  later filing (one case); the method page says so.
- EDGAR accepts only a `Compromise Ledger <email>` User-Agent, so crawlers can now choose that
  form (`CrawlerMeta.user_agent`).
- Suppressing an organization removes its incidents.

Also deployed 2026-10-28: `gold.incident_filings` and `gold.incidents` group a company's
filings into one incident (an amendment joins the latest incident; an original filing within 90
days of the previous one joins it), `/api/v1/incidents`, and the incident timeline page
(`/incidents`). First build: 92 incidents at 92 companies since 2023-12-18, 58 of them under
Item 1.05. The CSAF crawler moved to Phase 2 (decided 2026-11-12): it covers vendor advisories
rather than attacked organizations, and was not started. The STIX extension definition for incidents
comes with the STIX exporter (Phase 3).

**Phase gate**

- [x] Crawlers run on a schedule without manual intervention for 2 weeks. (Every scheduled
  run from 2026-10-29 through 2026-11-12 succeeded.)
- [x] README and docs accurate for a new reader. (Reviewed 2026-11-12.)

Gate 1b closed on 2026-11-12, which completes Phase 1. Phase 2 is the current phase.

## Phase 2 — Depth

**Goal:** data quality and richer exploration.

**Deliverables**

- Entity resolution for organizations, vendors, and products, beyond the curated alias table.
- LLM-assisted extraction from unstructured articles, with a labeled evaluation set built first.
- Full confidence scoring and claimed/reported/confirmed status transitions.
- Mark incidents that reached the organization through a third party (a vendor's breach), so they aren't read as attacks on its own systems.
- Dagster orchestration replacing the CLI runner. **Deployed 2026-11-14**
  ([ADR 0007](adr/0007-dagster-trigger-after-declared-source-order.md)).
- Additional CVE sources: CVE List V5 and CISA Vulnrichment, to fill gaps in NVD enrichment.
- A generic CSAF 2.0 advisory crawler, covering many vendors through their `provider-metadata.json`
  (moved from 1b). **Built 2026-12-10** (step 6); one security vendor publishes CSAF and allows it.
- Organization and vendor profile pages.
- ~~DuckDB-WASM in-browser SQL.~~ Dropped 2026-12-10 (see below).
- `standard` profile components (ClickHouse, NATS, Lakekeeper) and GraphQL, each added when its ADR 0002 need appears rather than by default.

**Order (accepted 2026-11-13)**

Gate work first, then sources, then the pages that use them. Sizes are rough: S is days, M a
week or two, L longer.

1. **Provenance and gate evidence (S).** Add the missing provenance columns to row-level
   exports (`incidents` lacks `crawled_at`, `vendors` lacks `confidence`, `vendor_cve_counts`
   lacks `source_url`, `confidence`, and `license`), and add a test that fails when a row-level
   gold export leaves one out. Record the evidence for failure detection. Also here: rehearse a
   restore from backup, and log Caddy's 404s below error level.
   **Done 2026-11-13.** The columns are added and the test is in place. The restore rehearsal
   unpacked the newest nightly backup into a scratch volume and rebuilt the exports: all 30
   files matched the live ones byte for byte, and `ledger check` passed. Caddy already logged
   404s at info, so it needed no change.
2. **Third-party incidents (S–M).** An additive incident field set by phrase rules plus a
   curated override list, starting from the three cases found in the 8.01 hand check. A vendor
   is named only when the company's own filing names it.
   **Done 2026-11-13, as a curated list only** (`data/seeds/third_party_incidents.csv`, schema
   0.8.0): the parser sees EDGAR search metadata, not filing text, so phrase rules would need the
   crawler to fetch each filing. Gold marks the whole incident (`via_third_party`,
   `third_party`), and the incidents page and API show it. New 8.01 incidents are checked by
   hand.
3. **CVE List V5 and CISA Vulnrichment for KEV CVEs (M).** Fills CVSS, CWE, and affected
   products where NVD lags, and gives most vulnerability facts a second source for
   corroboration scoring. Record the CVE Program's terms and attribution in the manifest.
   **Built 2026-11-13, deployed 2026-11-14** (`cve-list`, schema 0.9.0): the assigning CNA, the
   reservation date, the CNA's CVSS base score next to NVD's own, and CISA's SSVC decision
   points, on `gold.vulnerabilities`. Records come from the CVE Project's `cvelistV5`
   repository, one request per KEV CVE, then a twenty-eighth of them each day. No KEV entry
   lacked a CVSS score or CWE in NVD, so the gain is the new fields and a second source, not
   gap filling. Affected-product names are not taken yet (step 4), and corroboration scoring
   is still to do.
   Built with it, at the maintainer's request for more sources:
   - **Crawl inputs.** A crawler declares the lakehouse facts it queries by and the sources
     that run before it (`CrawlerMeta.inputs`, `after`), and can ask whether bronze already
     holds a URL (`ctx.seen`). The daily job runs sources in that order.
   - **EPSS before listing** (`epss`): each KEV CVE's exploit-prediction score on the day
     before CISA listed it.
   - **Signals** (`gold.vendor_signals`, `gold.security_vendor_signals`,
     `/api/v1/stats/signals`, a dashboard section). First local run, 2026-11-13, 1,781 KEV
     entries: 52% of security vendors' entries (81 of 156) are automatable with total
     technical impact, against 31% (500 of 1,625) for everyone else; 31% (49 of 156) had no
     EPSS score the day before listing, against 17%; of those scored, 75% (80 of 107) were
     under 0.1, against 61%. CNA and NVD base scores show no systematic gap (14 lower and 13
     higher of 54). Microsoft and Fortinet publish temporal scores in the base-score field, so
     the base score is recomputed from the vector for those.
   - **Washington breach notices** (`wa-breach-notices`, `/breaches`): 1,698 notifications
     since 2015, published as statistics only (`gold.breach_notice_yearly`,
     `gold.breach_notice_groups`). The median time from a breach starting to the organization
     becoming aware fell from over 100 days before 2021 to about a week; the median time from
     awareness to notifying the Attorney General rose from about 35 days to about 100, and 88%
     of 2023 to 2025 notices came more than 30 days after awareness.
4. **Entity resolution with a metric (M).** Link attacked organizations to vendors (both HPE and
   Microsoft appear on both sides today) and match vendor names across KEV, NVD CPEs, and CVE
   records, with the measurement described in the gate below.
   **Built 2026-11-15, labels reviewed 2026-11-16.** `pipelines/src/ledger_pipelines/entities.py`
   resolves the CNA that assigned each CVE, SEC filers, and third parties named in filings to
   curated vendors or SEC filers, by five explainable rules (alias table, CPE name, normalized,
   without spaces, and a prefix rule for CNA names), and never guesses between two entities.
   Results go to `silver.entity_links` (schema 0.11.0), `gold.entity_links`, and
   `gold.entity_resolution_summary`, which publishes names, resolved, unresolved, and
   distinct-entity counts per source. On the frozen snapshot in `tests/entity-resolution/` (205
   labelled names, 123 of them with no match): precision 1.000 (73 of 73), recall 0.890 against
   0.671 for the alias table alone. A check on CISA's 295 vendor names, which the rules were not
   tuned on, found one false merge (`D-Link and TRENDnet`); the prefix rule now skips names that
   join two parties. Of the 9 names still missed, 7 got curated aliases on 2026-12-10 (Chrome,
   NetScaler, `3DS`, `HITVAN`, `brocade`, `facebook`, `hpe`): with the current seeds, recall on
   the frozen names is 0.976 at precision 1.000. `BT` and `SN` stay unresolved, since an alias
   matches every source and `BT` is as likely to be British Telecom. F5, Microsoft, and HPE now link as
   both vendors and SEC filers, and Evertec, named in Popular's filing, links to its own filings.
   **Breach-notice names, deployed 2026-11-16** ([ADR 0008](adr/0008-rule-based-name-grouping-before-probabilistic-linkage.md),
   schema 0.12.0): the 1,612 notifier names are grouped by core name and linked to vendors and
   SEC filers, in silver only. Splink was tried first and did worse than the rule on 125
   hand-labelled pairs (precision 0.954 against 1.000), so it was not added. Published as counts
   (`gold.breach_notifier_summary`): 1,582 organizations behind 1,698 notices, 79 of them filing
   more than once, and 17 SEC-incident companies that also filed a notice.
5. **Vendor and organization profile pages (M).** Each organization page shows the incident
   status, the filings, the third-party mark, and the corrections link.
   **Built 2026-12-10**, from the existing gold exports (no new table): `/vendors` lists every
   vendor with KEV entries, a CVE count, or a link from an incident. `/vendors/<slug>` shows its
   KEV entries and products, its CVE share and signals where measured, the names its CNA goes
   by, and its SEC filer. `/organizations/<cik>` shows each incident with its status, filings,
   and third-party mark, the vendor it also is, and other companies' incidents that name it as
   the third party. Each page has a corrections link that quotes the record's ID. A company and a
   vendor are linked only at a match confidence of 85 or more, which every rule allowed for SEC
   and third-party names meets; organization pages carry `noindex`. The dashboard and incident
   list link to the profiles.
6. **CSAF 2.0 crawler (L).** Start with a handful of security vendors, checking each provider's
   terms; metadata and links only, never advisory text.
   **Built 2026-12-10** (`csaf`, schema 0.13.0, [ADR 0009](adr/0009-keep-extracted-facts-for-copyrighted-documents.md)).
   Of the 21 curated security vendors, only Palo Alto Networks (about 570 documents) and Trend
   Micro (9) publish CSAF, and Trend Micro's website terms forbid automated access, so one
   provider is crawled. Both publish a bare directory listing rather than ROLIE feeds, so release
   dates and CVEs exist only inside the documents, which also carry the vendor's text. Decided
   with the maintainer: fetch each document and keep only its facts. The SDK gained
   `ctx.get(url, keep=Reduction)`, which stores a reduced body instead of the served one and
   records it in `RawDocument.reduced_by`; the text is never written, not even to bronze or
   backups. `gold.advisories` lists each advisory's ID, dates, CVEs, highest CVSS score, and link;
   `gold.kev_vendor_advisories` matches each of the vendor's KEV entries to its earliest covering
   advisory and counts the days before CISA's listing; the vendor's profile page links each entry
   to that advisory.
   Palo Alto's documents are VEX, so CVEs its products are not affected by are kept apart.
   First live run, 2026-12-10, into a scratch lake: 572 documents in under ten minutes, none
   skipped, stored as 2.5 MB of reduced JSON with no notes, remediations, references, product
   tree, or copyright text. 570 advisories (2012 to 2026): 470 per-CVE documents and 100
   bulletins about third-party components, covering 3,185 affected CVEs, with 653 listed as not
   affecting Palo Alto's products. Some KEV entries have no CSAF document (CVE-2024-0012), and
   some advisories came the day CISA listed the flaw (CVE-2024-9474). The documents declare CSAF
   2.1 in 2.0's field layout and carry no CWE IDs.
   **Reviewed 2026-12-10: the timing measure dropped from the site.** Palo Alto Networks
   assigns its own CVE IDs, so an advisory's first release matched the CVE's publication date in the
   three cases checked, and Time to KEV already measures that. The gold column stays in the
   export. What CSAF adds is the third-party bulletins and the not-affected statements.
   **Wider CSAF crawling parked, 2026-12-10.** A survey of all 283 curated vendors
   ([research record](research/2026-12-10-csaf-provider-survey.md)) found 13 that publish CSAF,
   nine with bulletins about third-party components, and two whose terms clearly allow
   collection (Red Hat, Intel); only Red Hat has both. The rule set beforehand was four or five
   vendors with both, for a cross-vendor measure of the days between an upstream CVE and the
   vendor's advisory that its products are affected. Only Palo Alto Networks, Fortinet, and
   Trend Micro among them are security vendors, so the measure would mostly compare industrial
   and general IT vendors. Rolling bulletins would also need the revision history, which
   `csaf-facts/1` drops. Revisit if Fortinet or Trend Micro grants permission, or if more
   security vendors publish CSAF.

**Deferred until a trigger occurs**

- **Naming the organizations in breach notices:** decided 2026-11-14 to publish statistics
  only (DATA_POLICY.md). Revisit at step 5, after matching notices to SEC filers (step 4) and
  asking the Attorney General's office about reuse terms.
- **SEC company metadata** (industry code, exchange, former names, from `data.sec.gov`) for
  incidents by sector and for step 4; assessed 2026-11-13, small. It needs silver to hold
  more than one row per organization, which the incident views don't expect yet.
- **CWE names** as a seed built from MITRE's CWE download, to label weakness classes; the CWE
  API can't be crawled under the SDK's robots.txt rule (its robots.txt is unreachable).
- **HHS breach portal and CISA's Secure by Design pledge list:** assessed 2026-11-13. The
  portal has no stable structured download and names many individual practitioners; the
  pledge list has no signing dates and is only useful once vendor names resolve (step 4).
- **LLM extraction:** no free-text source exists yet, and the trigger also needs a labeled
  evaluation set.
- **Status transitions:** every current source is `confirmed`; they come with the first
  `reported` or `claimed` source. Corroboration scoring is built with step 3.
- **ClickHouse, NATS, Lakekeeper, GraphQL:** none of their ADR 0002 needs has appeared.

**Decided 2026-12-10:** DuckDB-WASM is dropped. The published data is about 1 MB and every
table is already downloadable as Parquet, CSV, and JSON, so in-browser SQL would add a large
client bundle (and a looser content security policy for WebAssembly) for little a visitor can't
do with the downloads and a local DuckDB. Revisit only if visitors ask for it.
**Decided 2026-11-15** (for step 4): the gate's labelled set includes names of different kinds
(CNA to vendor, SEC filer to vendor, third party to vendor or filer), with precision reported per
kind; labels are drafted with their evidence and reviewed by the maintainer; existing gold views
may gain additive columns (already the practice); profile pages show a company-vendor link only
above a confidence threshold, and organization pages are not indexed by search engines at first.
**Decided 2026-11-14:** EPSS scores are redistributed with FIRST's requested attribution,
crediting Empirical Security and FIRST; breach-notice organizations are not named; publication
dates take the earlier of the CVE List's and NVD's. **Earlier open questions, since answered above:** may existing gold views
gain additive columns, or does every change need a
new view (step 1)? Should search engines index organization pages (step 5)?

**Phase gate**

- [x] Entity resolution measurably reduces duplicates (measured 2026-11-15: precision 1.000,
  recall 0.890 against 0.671; labels reviewed by the maintainer 2026-11-16): on a frozen snapshot with a hand-labeled
  set of 100–150 name pairs checked into the tests, precision is at least 0.98 (a false merge
  misattributes an incident) and recall beats the alias table alone; distinct-entity and
  unresolved counts are published.
- [x] Every published fact carries source, crawl time, and confidence: every row-level gold
  export has a source URL, crawl time, confidence, and license, enforced by a test;
  aggregates name their `sources`. (2026-11-13: `test_every_published_fact_carries_provenance`.)
- [x] Crawler failures are detected automatically within 24 hours, per source (staleness,
  empty or failed runs, yield drops) and for the job itself (dead-man's switch). (Every source
  runs daily and `ledger check` alerts through ntfy on a failed, empty, or shrunken run;
  healthchecks.io alerts within 2 hours when the job fails or doesn't report. Both verified by
  the 2026-10-28 drill.)

Gate 2 closed on 2026-12-10, at the maintainer's call, with every planned step built and the
server running them. Three deliverables were never planned as steps and stay deferred until
their triggers occur (see "Deferred until a trigger occurs" above): LLM-assisted extraction,
status transitions, and the `standard` profile components. Phase 3 is the current phase.

## Phase 3 — Credibility

**Goal:** threat-intel interoperability and hardened security engineering.

**Deliverables**

- Tor leak-site metadata crawlers in an isolated container (per [DATA_POLICY.md](DATA_POLICY.md)). Starts only after the corrections process has handled at least one real request.
- TAXII 2.1 feed; STIX bundle exports.
- Supply-chain pipeline: SBOMs, cosign-signed multi-arch images, SLSA provenance.
- OpenBao for secrets; observability stack with a public status page.

**Order (accepted 2026-12-10)**

Gate work first, smallest first. The leak-site crawlers come last because they may not start
until the corrections process has handled a real request, and none has arrived yet.

1. **Published, signed images (M).** Images are built on the server today, so there is nothing
   to sign. A release workflow builds the `linux/amd64` and `linux/arm64` images, pushes them to
   the GitHub Container Registry, signs them with cosign (keyless, through GitHub's OIDC token),
   and attaches a Syft SBOM and SLSA build provenance as attestations. The server pulls images by
   digest instead of building them. The README shows how to verify an image. Meets the second
   gate check.
   **Built and verified 2026-12-10.** `.github/workflows/release.yml` publishes
   `ghcr.io/csp4z/compromise-ledger-{api,job,caddy}`, tagged `sha-<commit>` and `main`, built
   under QEMU for arm64. Signatures and the SBOM attestation are cosign's; provenance is
   `actions/attest-build-provenance`. `make deploy` pulls the images for the checked-out commit,
   checks each signature against the workflow's identity, and tags the verified digest as the
   local name Compose already uses, so the Compose file is unchanged and `make up` still builds
   locally. The first release run (commit `76f01a6`) published all three images in about six
   minutes, each for both architectures. The README's commands verified the signature, SBOM and
   provenance of each without registry credentials, and a signature check against another
   workflow's identity failed, as it should. On a clean checkout in a local arm64 VM,
   `make deploy` verified the images and started the stack with its health checks passing; it
   refused a checkout with local changes, a missing cosign, and a commit with no images. Stopping
   on a partly published commit left one new image tagged for Compose, so the script now verifies
   all three before tagging any. The SBOM lists the amd64 image only. The server has run the
   published images since 2026-12-10 (commit `cbaf18d`).
2. **STIX 2.1 bundle export (M).** Generated from silver and gold after corrections, as
   ADR 0004 intends: vulnerabilities, vendor and organization identities, incidents, and the
   relationships between them, with provenance carried as external references and confidence.
   Breach notices stay out, as statistics only. Published with the other exports and listed in
   the manifest.
   **Built 2026-12-10** (schema 0.14.0): `stix-bundle.json`, with the mapping and the four
   property extensions described in [STIX.md](STIX.md). It reads gold only, so corrections are
   applied and no notifier's name is in reach. From the live export of that day it holds 5,686
   objects (1,821 vulnerabilities, 741 products, 380 identities, 96 incidents, 2,642
   relationships, 10 MB), and OASIS's validator finds no errors. An incident that happened at a
   supplier is linked to the filer with `related-to`, never `targets`. Importing it into
   OpenCTI or MISP is checked in step 3.
3. **TAXII 2.1 feed (M).** Read-only, serving the STIX bundle as one collection from the
   existing API, so no new service is added. Verified by a one-off OpenCTI or MISP run on a
   machine other than the server, recorded here. Meets the first gate check.
   **Built and verified 2026-12-10** (schema 0.15.0): the API serves the feed at `/taxii2/`
   ([how to subscribe](STIX.md#taxii-21-feed)). `ops.stix_versions` remembers what was published
   and when, so subscribers get only what changed, and a withdrawn record reaches them as
   `revoked` ([ADR 0010](adr/0010-published-stix-versions.md), proposed). OpenCTI 7.261124.0, in a
   disposable VM on a development machine, subscribed through the project's Caddy and API
   images and read all 5,686 objects of that day's live export: 1,821 vulnerabilities, 741
   products, 380 organizations, and 96 incidents, matching the export. It refused only the
   `duplicate-of` links between organizations, a type it doesn't allow there. It then applied a
   changed record and two withdrawn organizations with their incidents. Three problems found on
   the way are fixed: `taxii2-client` paged the manifest forever, addresses without a
   trailing slash were redirected to a wrong one behind Caddy, and OpenCTI merged withdrawn
   organizations because they shared a name.
4. **Public status page (S).** Crawler freshness from `ops.crawl_runs`, prerendered with the
   site. The observability stack (Prometheus, Grafana, Loki) waits for a need the status page
   and ntfy alerts can't meet.
5. **Leak-site crawlers (L).** Only after a real correction request has been handled. Tor
   runner in its own container and network, listing pages only, tests proving file links are
   never followed, post URLs stored as hashes, everything `claimed`. Needs an ADR for the runner
   and a source assessment by the advisor. Meets the third gate check.

OpenBao is left out: the server has a handful of secrets, all in its `.env`, and SOPS covers
anything that has to be shared. It is added when there are enough secrets to need a server
(ARCHITECTURE.md, Secrets).

**Phase gate**

- [x] TAXII feed consumed successfully by OpenCTI or MISP. (OpenCTI 7.261124.0, 2026-12-10, from a
  local copy of the live export.)
- [x] Signed images and SBOMs verifiable from the README instructions. (Verified 2026-12-10 on
  the first published images, commit `76f01a6`.)
- [ ] Leak-site crawlers verified to fetch listing pages only (tests prove file links are never followed).

## Phase 4 — Scale and portability

**Goal:** portable Kubernetes deployment and advanced exploration.

**Deliverables**

- Helm charts for every service; Argo CD GitOps.
- OpenTofu modules for the ephemeral AWS `full` environment, with auto-teardown and a budget alert.
- Kafka (Strimzi), Apicurio schema registry, and OpenSearch via operators in the `full` profile.
- Optional graph store and relationship explorer.
- Automated weekly trend report.

**Phase gate**

- [ ] `full` environment deploys and tears down from one command or workflow.
- [ ] The same Helm charts run on local k3d, a single server, and AWS.

## Decisions

| Decision | Status | Where recorded |
| --- | --- | --- |
| Table format and catalog | Decided: Apache Iceberg; SQLite catalog in Phase 1, Lakekeeper when needed | [ADR 0003](adr/0003-iceberg-with-sql-catalog.md) |
| Data model and IDs | Decided: STIX-aligned columnar tables, deterministic UUIDv5 IDs | [ADR 0004](adr/0004-stix-aligned-columnar-model.md) |
| Code license | Decided: Apache-2.0 | [LICENSE](../LICENSE) |
| Dataset license | Decided: CC BY 4.0 | [LICENSE-DATA](../LICENSE-DATA) |
| Object storage | Decided: SeaweedFS | [ADR 0002](adr/0002-small-stack-and-component-triggers.md) |
| Frontend framework | Decided: SvelteKit, prerendered from the gold exports | [ADR 0005](adr/0005-sveltekit-static-frontend.md) |
| Domain name | Decided: `cl.kuricove.com` | — |
