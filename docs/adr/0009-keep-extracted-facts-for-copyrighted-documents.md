# ADR 0009: Keep extracted facts, not the raw body, for copyrighted documents

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

Bronze keeps every fetched body as a content-addressed blob, so a parser fix is replayed without
re-crawling (crawlers/README.md). Every source so far is public-domain or openly licensed data
(CISA, NVD, the CVE List, EPSS, SEC filings, state notices), so keeping the body is harmless.

Roadmap Phase 2, step 6 adds vendor security advisories in CSAF 2.0, the OASIS format for
machine-readable advisories. [DATA_POLICY.md](../DATA_POLICY.md) says vendor advisories are
copyrighted, and that the project stores structured metadata and a link, never a copy of the
text. A CSAF document mixes both: its tracking ID, release dates, CVE IDs, CWE IDs, and CVSS
scores are facts, while its `notes`, `remediations`, and threat details are the vendor's prose.

What the providers publish (checked 2026-12-10):

- Of the 21 curated security vendors, only **Palo Alto Networks** (570 documents, TLP:CLEAR) and
  **Trend Micro** (9) publish CSAF. Sophos and SonicWall serve web pages at the standard path,
  and the rest return 404. The BSI aggregator lists no other security vendor.
- Both use the **directory** distribution: `changes.csv` lists file paths and last-change
  times. There is no ROLIE feed, so no title, release date, or CVE list exists outside the
  documents themselves.
- **Trend Micro's** website terms forbid access "via any automatic device, process or means of
  access such as a robot or spider" and limit use to "personal, non-commercial use". Its CSAF
  files are on that website, so it is not crawled.
- **Palo Alto Networks'** terms forbid reproducing site content without permission; their ban on
  crawling and bots sits in the Community forum rules. Its robots.txt allows the CSAF path.

Three options were weighed with the maintainer:

1. **Directory listing only:** advisory ID, link, and last-change time. No release date, so it
   cannot answer whether a vendor published an advisory before CISA listed the flaw, and Palo
   Alto's CVE records already link to its advisories.
2. **Fetch each document and keep only its facts** (this decision).
3. **Keep the full document in bronze** and publish only facts. The richest and simplest, but
   it stores the vendor's text, in backups too, which the data policy's reading of "we store
   structured metadata and a link" rules out.

## Decision

- **A crawler may reduce a body before it is stored.** `CrawlContext.get(..., keep=Reduction)`
  applies a named, versioned, deterministic projection to the body and returns only its output.
  The runner stores that output as the blob and its SHA-256 as the raw document ID, exactly as
  for any other body. The original body is never written anywhere.
- **The bronze row says so:** `RawDocument.reduced_by` (schema 0.13.0) names the projection and
  its version (`csaf-facts/1`). A row without it holds the body the server sent.
- **A projection is an allowlist of fields, not parsing.** It keeps named fields and drops
  everything else, so a new field upstream is dropped until the projection is changed on
  purpose. For CSAF it keeps the tracking ID, status, version, and dates; the publisher; the
  TLP label; the title; and per vulnerability, the CVE ID, CWE ID, and CVSS v3 base score,
  severity, and vector. Notes, remediations, threats, references, acknowledgments, and the
  product tree are dropped. The title is kept as an identifier, like a link's text.
- **Replay still works** from the reduced bodies. A fact the projection dropped can only be had
  by re-crawling with a new projection version, which `ctx.seen` does not prevent once the
  crawler asks for it.
- **A document that can't be reduced is skipped and reported** (`ctx.skip`), like a transient
  failure, rather than failing the source: it will never reduce on a later run either.
- **Published output follows the data policy:** gold carries the facts and a link to the
  vendor's document, never text beyond the title.
- **Trend Micro is not crawled** while its terms forbid automated access. The crawler takes a
  list of providers, so it can be added if Trend Micro grants permission.

## Consequences

- Bronze no longer always holds what the server sent. Anyone debugging a CSAF parse sees the
  reduced document; checking the original means fetching it again.
- Projection changes are versioned. Bumping the version and re-crawling replaces documents
  rather than adding facts to old ones.
- The SDK gains one optional argument and the schema one optional field; existing crawlers are
  unchanged.
- One vendor in, one out: CSAF coverage of security vendors is thin, and the method page must
  say so. More providers are added one at a time, after checking their terms.

## Later findings (2026-12-10)

A survey of all 283 curated vendors ([research record](../research/2026-12-10-csaf-provider-survey.md))
corrects three facts in the context above. The decision is unchanged.

- **Fortinet also publishes CSAF**, one file per advisory linked from its advisory pages, with
  no provider metadata, so the standard discovery method missed it. Its robots.txt disallows the
  links to those files, and its terms were not read; it is not crawled.
- **Trend Micro's documents carry a CC BY 4.0 notice.** That settles reuse of the facts, not the
  website terms' ban on automated access, so Trend Micro stays out unless it grants permission.
- **Palo Alto Networks' documents declare CSAF 2.1** (all 570 in the first live run), but keep
  2.0's field layout (`scores`, and no `cwes` or `metrics`), so `csaf-facts/1` reads them as
  intended. A provider using 2.1's `metrics` and `cwes` needs a new projection version. None of
  Palo Alto Networks' documents carries a CWE ID.

Only Red Hat's terms clearly allow collection among the vendors that publish bulletins about
third-party components, so a cross-vendor measure of how long vendors take to report such flaws
was parked (ROADMAP.md, Phase 2 step 6).
