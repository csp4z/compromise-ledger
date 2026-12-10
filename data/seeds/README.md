# Seed data

Curated reference data, changed through reviewed PRs and licensed
[CC BY 4.0](../../LICENSE-DATA) like the rest of the dataset. `ledger resolve` reads the vendor
files to map the vendor names sources use to canonical vendors. Every gold build reads
`third_party_incidents.csv`.

## `vendors.csv`

| Column | Meaning |
|---|---|
| `slug` | Canonical ID, lower-case and hyphenated. Part of every vendor and product ID, so it never changes once published. Renames go in `vendor_aliases.csv`. |
| `name` | Display name. Also matched against source names. |
| `is_security_vendor` | `true` or `false`, by the rule below. |
| `source` | Citation for a `true` (required): usually the vendor's own site, where it describes its business. |
| `note` | Primary business for security vendors; the reason for borderline `false` calls. |
| `cpe_vendor` | Optional. The vendor's name in NVD's CPE dictionary (`paloaltonetworks`), used to count its CVEs in NVD. See below. |

### Who counts as a security vendor

A vendor counts if **security is its primary business**: what it is mainly known for and earns
most of its revenue from. A generalist with a security product line does not count, even a
large one. So Cisco (networking), Microsoft, and Juniper are `false`, while Fortinet, Palo Alto
Networks, and Sophos are `true`.

The rule is applied to the company the source names, at the time of the record. An acquired
security company keeps its own row (Pulse Secure is `true`, although Ivanti now owns it), and
its old products stay attributed to it.

Borderline calls carry a note with the reason, so they can be revisited in review. Current
borderline `false` cases: F5, Splunk, Acronis, Versa, and the networking vendors with firewall
lines (Cisco, Juniper, Zyxel). Borderline `true` cases:

- **Ivanti:** it markets itself on securing access and endpoints, and its KEV entries are mostly
  Connect Secure (the former Pulse Secure VPN) and endpoint and mobile management.
- **Fortra:** it describes itself as a cybersecurity company. That includes Cobalt Strike, an
  attack-simulation tool, and GoAnywhere, a file-transfer product.

"Security vendor" therefore covers offensive and security-adjacent tools from security
companies, not only defensive products.

### `cpe_vendor`

The `nvd-cve-counts` source asks NVD, once per vendor with a `cpe_vendor`, how many CVEs name
that vendor in their CPE configurations, and how many of those are in KEV. The gold table
`vendor_cve_counts` gives the share that reached KEV.

It is filled for every security vendor and, for comparison, the 20 other vendors with the most
KEV entries; each request takes about 6 seconds at NVD's rate limit, so the list stays short. The
names come from the CPEs NVD assigns to the vendor's KEV CVEs. Each vendor has one name, so a
vendor's CVEs filed under an acquired company's name are left out of both counts (Fortra's
under `helpsystems`, Ivanti's under `mobileiron`; Pulse Secure keeps its own row).

## `vendor_aliases.csv`

Other names for a vendor: `alias`, `vendor_slug`, `note`. Matching is exact after Unicode
normalization, case folding, and whitespace collapsing, so `QNAP Systems` needs an alias but
`qnap ` does not. Each name may map to only one vendor.

Aliases also hold the short names CNAs go by (`Chrome`, `NetScaler`, `HITVAN`), which entity
resolution (`ledger_pipelines.entities`) matches against CVE records. An alias matches that exact
name from every source, including SEC filers and breach notices, so a short name that could
mean another organization stays out: `BT` (BeyondTrust's CNA name, but also British Telecom) and
`SN` (ServiceNow) are left unresolved.

Some names are left unresolved on purpose. `D-Link and TRENDnet` names two vendors, and
`Npm package` names none. They appear in `ops.unresolved_vendor_names` with every other name that
doesn't match, which is published so the gaps are visible.

## `third_party_incidents.csv`

SEC filings whose incident happened at a **third party**: a vendor or service provider that held
the company's or its customers' data, rather than in systems the company runs. A company's own
cloud accounts, and software it runs itself, don't count, even when a vendor's flaw was
exploited. Gold joins the list to incidents by accession number, so the whole incident is marked
(`via_third_party`), and the site shows it next to the company.

| Column | Meaning |
|---|---|
| `sec_accession` | The filing that describes it, as in the `incident_filings` download. |
| `third_party` | The vendor's name, **only when the filing itself names it**. Otherwise empty. |
| `note` | What the filing says, in a sentence. No quotes beyond a few words, and no names of people. |

The parser sees only EDGAR's search metadata, not filing text, so nothing finds these
automatically: read each new Item 8.01 incident's filing and add a row when it fits. `make check`
validates the file (`pipelines/tests/test_third_party.py`).

## Changing seeds

- Add a vendor when a source introduces a new name: check `ops.unresolved_vendor_names` after
  `ledger resolve`.
- Cite a source for every `true`, and give the reason for any borderline call.
- `make check` validates both files (`pipelines/tests/test_resolve.py`).
