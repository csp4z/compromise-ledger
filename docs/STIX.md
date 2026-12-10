# STIX 2.1 bundle

Every export includes `stix-bundle.json`: the dataset as one [STIX 2.1](https://docs.oasis-open.org/cti/stix/v2.1/stix-v2.1.html)
bundle, for threat-intelligence tools. Download it from
<https://cl.kuricove.com/files/stix-bundle.json>; `datasets.json` lists its checksum and object count.

It is a projection of the gold tables ([ADR 0004](adr/0004-stix-aligned-columnar-model.md)), built by
`pipelines/src/ledger_pipelines/stix.py` after corrections are applied. The same data always
gives the same file.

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

**Not in it:** breach notices filed with state attorneys general. They are published as
statistics only ([DATA_POLICY.md](DATA_POLICY.md)), and the bundle reads no table that names a
notifier.

## Extensions

What STIX has no field for is in property extensions, each described by an
`extension-definition` object in the bundle and a JSON Schema in [`schemas/json/`](../schemas/json/):

| Extension | On | Holds |
|---|---|---|
| Provenance | every fact | Source URLs, raw document IDs, crawl time, parser, confidence, upstream licenses |
| Vulnerability | `vulnerability` | KEV dates and ransomware use, CVSS (NVD's and the CNA's), SSVC, EPSS before listing |
| Identity | `identity` | Vendor or SEC filer; slug, security-vendor flag, CIK, tickers |
| Incident | `incident` | Status (claimed, reported, confirmed), dates, materiality, third party |

Keep an incident's status and the source attribution when you reuse the data. The bundle's own license,
CC BY 4.0, is a marking on every object, next to TLP:WHITE (TLP 2.0's CLEAR).

## Versions and withdrawn records

- **IDs never change** for the same CVE, vendor, company, or filing.
- **`created`** is the date of the event (the KEV listing, the first filing), or the start of
  the dataset for objects without one. **`modified`** is the latest of the source's last crawl, a
  correction to the record, and the last change to this mapping. It can move when nothing else
  in the object did.
- **A withdrawn record is absent** from the next bundle; no `revoked` object is published for
  it. Replace your copy with each new bundle rather than merging into it, or a withdrawn
  record will stay. `corrections_log` lists the IDs of withdrawn records.

## Validation

A test checks the bundle with the OASIS [`stix2-validator`](https://github.com/oasis-open/cti-stix-validator)
and checks each extension against its schema. The bundle has no errors. The validator also
reports three recommendations it doesn't follow, on purpose:

- IDs are UUIDv5, so that they are stable (ADR 0004). STIX recommends UUIDv4 for most objects.
- External references carry no hash of the page they link to. The provenance extension has the ID
  of the document that was read, which is its SHA-256.
- `has` from `software`, and `targets` from `incident`, aren't in STIX's suggested lists, which give
  neither type any relationships.
