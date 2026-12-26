# Data Policy

Compromise Ledger is a reference dataset about security incidents and vendor product flaws. It is **not** a source of breached data, and it is designed so that it can never become one.

## What we collect

- **Incident metadata:** affected organization, sector, dates (occurred, disclosed, reported), attack type, claimed or attributed threat actor.
- **Vendor and product metadata:** vendor, product, version ranges, advisory identifiers, CVEs, known exploitation status.
- **Provenance:** source URL (or, for leak sites, a hash of the post URL), source type, crawl timestamp, parser version, upstream license, and confidence score for every fact.

**Copyrighted text is never kept.** Vendor advisories are copyrighted, so only their facts and a link to
the original are stored. Where the facts exist only inside the advisory, the crawler reduces each
document to an allowlist of facts before storing anything, so the text isn't in raw storage or backups
either ([ADR 0009](adr/0009-keep-extracted-facts-for-copyrighted-documents.md)). A provider whose terms
forbid automated access is not crawled.

## What we never collect

- Leaked files, data dumps, samples, screenshots of stolen data, or download links to any of them.
- Personal information about individuals affected by an incident.
- Credentials, secrets, or access details of any kind.
- Content from leak sites beyond the listing metadata above.

Downloading leaked files is impossible by design, not only by policy: crawlers parse listing pages only
and do not follow file links.

## Claims vs. confirmed facts

Threat-actor leak-site posts are frequently exaggerated, recycled, or false. Each incident carries a status:

| Status | Meaning |
| --- | --- |
| **Claimed** | Asserted by a threat actor; not independently corroborated. |
| **Reported** | Reported by credible media or researchers. |
| **Confirmed** | Acknowledged by the organization, a regulator filing, or an official notice. |

Status only moves forward when a qualifying source is added, and that source is shown alongside it.

Two further flags can apply at any status:

| Flag | Meaning |
| --- | --- |
| **Disputed** | The organization or a credible source contests the record. An incident or CVE is shown with the dispute; disputed leak-site claims are hidden while under review. |
| **Retracted** | The original source withdrew the claim. The record is removed from published data, and the change is logged. |

## Confidence scores

Each fact carries a confidence score from 0 to 100, set by its source. Scores don't yet rise when a
second source agrees.

| Source | Confidence |
| --- | --- |
| NVD | 97 |
| CVE List (CNA fields, CISA's SSVC) | 96 |
| CISA KEV, NVD CVE counts, EPSS (the score FIRST published for a day) | 95 |
| Vendor advisories (CSAF), Washington breach notices, SEC 8-K Item 1.05 | 90 |
| The project's own curation (vendor list, third-party incidents) | 90 |
| A name matched to a vendor or SEC filer, by rule | 75–95; 0 for no match |
| SEC 8-K, Item 8.01 (found by text matching) | 75 |

## Breach notices filed with regulators

State attorneys general publish the breach notices that organizations must file with them. A notice is
the organization's own statement to a regulator, so it supports **Confirmed**: its data was breached.
It does not say that its own systems were attacked, since the data's owner files the notice even when a
service provider was breached.

- **Only statistics are published.** No published table, API response, or page names a notifying
  organization, because a list of names would read as a list of organizations that were attacked. The
  Washington dataset also states no license.
- **What is kept:** the notifier's name, the dates it reported, the cause, the industry, and the number
  of residents affected. Nothing about those residents.
- **Individuals' practices:** a notifier can be one person's professional practice, so names with a marker
  such as PLLC, DDS, or "Law Office of" are withheld when the notice is parsed. This is a first cut.
- **Matching** notifier names to each other, to SEC filers, and to vendors happens inside the pipeline,
  and only the counts are published. Hand-labelled name pairs stay out of the repository.

This may be reconsidered only after asking the Attorney General's office about reuse terms, and any new
decision is recorded here first.

## Corrections and takedowns

Anyone may request a correction or removal, publicly or in private. [CORRECTIONS.md](../CORRECTIONS.md)
says how, with response targets. Outcomes are logged publicly without exposing the requester.

Entries that are accurate and sourced from public records are generally kept, but may be updated,
re-labelled, or annotated with the organization's response. A removed record leaves every published
table, and those keep no earlier versions.

## Dark-web collection safeguards

- Tor crawlers run in a network-isolated container with egress only through Tor.
- They read listing pages only; no file downloads, no interaction with actors, no payments, no accounts.
- They extract only an allowlisted set of metadata fields, accept HTML responses only, and enforce a response-size cap.
- Post URLs are stored as hashes and never published as links.
- Collection follows the hosting provider's acceptable-use policy.

## Clearnet crawling etiquette

Every crawler declares its rate limit, identifies itself with a User-Agent that includes a contact address, honors robots.txt and the source's terms of use, and records the source's license with each fact.

## Dataset license

The dataset is licensed under [CC BY 4.0](../LICENSE-DATA). Upstream sources keep their own terms, which are recorded in each record's provenance. Users of the dataset are expected to preserve source attribution and status labels.
