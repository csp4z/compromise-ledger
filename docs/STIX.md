# STIX 2.1 bundle and TAXII feed

The dataset is also published as [STIX 2.1](https://docs.oasis-open.org/cti/stix/v2.1/stix-v2.1.html)
objects, for threat-intelligence tools, in two ways:

- **A TAXII 2.1 feed** that sends only what changed ([below](#taxii-21-feed)).
- **One file, replaced daily:** <https://cl.kuricove.com/files/stix-bundle.json>. `datasets.json` lists
  its checksum and object count.

Both are generated from the gold tables after corrections are applied
([ADR 0004](adr/0004-stix-aligned-columnar-model.md)), by
[`stix.py`](../pipelines/src/ledger_pipelines/stix.py).

## TAXII 2.1 feed

| | |
|---|---|
| Discovery URL | `https://cl.kuricove.com/taxii2/` |
| API root | `https://cl.kuricove.com/taxii2/ledger/` |
| Collection ID | `357a2658-8100-4aa0-a649-2c339b66e393` (alias `compromise-ledger`) |
| Authentication | None. The feed is read-only |

In **OpenCTI**, add a TAXII feed under Data → Ingestion with version 2.1, the API root as its URL,
the collection ID, and no authentication. Any other TAXII 2.1 client works the same way.

The server implements every read endpoint of TAXII 2.1 with its filters. It returns at most 1,000
objects at a time, and only the latest version of each. The data changes once a day, so polling more
often than hourly gains nothing.

**Tested** with OASIS's [`taxii2-client`](https://github.com/oasis-open/cti-taxii-client) and OpenCTI
7.261124.0. Two things to know about OpenCTI:

- OpenCTI doesn't allow `duplicate-of` between organizations and logs an error for each. Everything
  else is imported.
- OpenCTI marks a withdrawn record revoked and replaces its name and description, but keeps its old
  name as an alias, and its old links. Delete revoked entities to remove them completely.

## What is in it

| STIX object | What it is | From |
|---|---|---|
| `vulnerability` | Each CVE in the dataset, with its CWEs, the vendor's advisory where known, and its sources | `gold.vulnerabilities`, `gold.kev_vendor_advisories` |
| `identity` | Each curated vendor, and each company that disclosed an incident to the SEC | `gold.vendors`, `gold.incidents` |
| `software` | Each product named in a KEV entry | `gold.kev_vendor_products` |
| `incident` | Each incident disclosed to the SEC, with its filings | `gold.incidents`, `gold.incident_filings` |

| Relationship | Meaning |
|---|---|
| `software` **has** `vulnerability` | The KEV entry names this product |
| `software` **related-to** `identity` | The product's vendor |
| `incident` **targets** `identity` | The company disclosed the incident, and no filing is marked as a third party's |
| `incident` **related-to** `identity` | The company disclosed an incident that happened at a third party. It was affected, but its own systems weren't the ones attacked |
| `identity` **duplicate-of** `identity` | An SEC filer that is also a curated vendor, matched by name |

**Not in it:** breach notices filed with state attorneys general, which are published as statistics
only ([DATA_POLICY.md](DATA_POLICY.md#breach-notices-filed-with-regulators)).

## Extensions

What STIX has no field for is in property extensions, each described by an
`extension-definition` object in the bundle and a JSON Schema in [`schemas/json/`](../schemas/json/):

| Extension | On | Holds |
|---|---|---|
| Provenance | every fact | Source URLs, raw document IDs, crawl time, parser, confidence, upstream licenses |
| Vulnerability | `vulnerability` | KEV dates and ransomware use, CVSS (NVD's and the CNA's), SSVC, EPSS before listing |
| Identity | `identity` | Vendor or SEC filer; slug, security-vendor flag, CIK, tickers |
| Incident | `incident` | Status (claimed, reported, confirmed), dates, materiality, third party |

A contested incident or vulnerability has the label `disputed`, and its extension says what is
contested (`dispute_note`). Both go away when the dispute is settled.

Keep an incident's status, any `disputed` label, and the source attribution when you reuse the
data. Every object is marked CC BY 4.0 and TLP:WHITE (TLP 2.0's CLEAR).

## Versions and withdrawn records

- **IDs never change** for the same CVE, vendor, company, or filing.
- **`created`** is the date of the event (the KEV listing, the first filing), or the start of
  the dataset for objects without one. **`modified`** is the export that first published this
  version. It moves only when the object's content changes: a source fetched again with the same
  facts is not a new version, so the provenance's crawl time is that of the published version
  ([ADR 0010](adr/0010-published-stix-versions.md)).
- **A withdrawn record is revoked in the feed:** subscribers receive a last version with
  `"revoked": true` and none of its former content. This covers records removed by a
  [correction](../CORRECTIONS.md), their relationships, and a withdrawn organization's incidents.
- **A withdrawn record is absent from the bundle.** Replace your copy with each new bundle rather
  than merging into it. `corrections_log` lists the IDs of withdrawn records.
- **Objects can also leave without being revoked**, when a source drops them, and `software` can't be
  revoked in STIX. Reload the whole feed now and then if that matters to you.

## Validation

A test checks the bundle with the OASIS [`stix2-validator`](https://github.com/oasis-open/cti-stix-validator),
which finds no errors, and each extension against its schema. The validator also warns about three
recommendations the bundle doesn't follow, on purpose:

- IDs are UUIDv5, so that they are stable (ADR 0004). STIX recommends UUIDv4 for most objects.
- External references carry no hash of the page they link to. The provenance extension has the ID
  of the document that was read, which is its SHA-256.
- `has` from `software`, and `targets` from `incident`, aren't in STIX's suggested lists, which give
  neither type any relationships.
