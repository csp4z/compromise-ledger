# Compromise Ledger

An open reference dataset and analytics site tracking **organizations that have suffered cyber attacks** and **security vendors whose own products have had security flaws**.

**New here? Start with the [visual tour](docs/OVERVIEW.md):** what the project does, how it
works, and where it is going, in diagrams and plain language.

Compromise Ledger is not a breach-data repository. It stores no leaked files or stolen data — only metadata about incidents and advisories, each linked to its public source with a confidence level.

## What it offers

Live now:

- **Security vendors' own products in CISA KEV** — a leaderboard and timeline, the share used in
  ransomware, the time from CVE publication to KEV listing, and the share of each vendor's CVEs
  that reached KEV.
- **What kind of flaws, and who saw them coming** — CISA's SSVC assessment of each KEV entry
  (can it be exploited automatically, with total control?), the exploit-prediction (EPSS) score
  on the day before listing, and the assigner's CVSS score against NVD's.
- **Incidents disclosed to the SEC** — a timeline of 8-K cybersecurity filings (Items 1.05 and 8.01).
- **Breach notices** — how long organizations take to notice a breach and to report it, from
  notifications filed with the Washington State Attorney General (statistics only).
- **Vendor and organization profiles** — each vendor's KEV entries, CVE share and signals, and
  its own security advisories where it publishes them; each SEC filer's incidents.
- **Open data** — every published table as Parquet, CSV, and JSON, with a checksummed manifest.
- **STIX 2.1 bundle** — vulnerabilities, vendors, products and incidents for threat-intelligence
  tools ([what is in it](docs/STIX.md)).
- **TAXII 2.1 feed** — the same objects as a subscription, for tools such as OpenCTI
  ([how to subscribe](docs/STIX.md#taxii-21-feed)).
- **REST API** — read-only, with OpenAPI docs.

Planned (see the [roadmap](docs/ROADMAP.md)): a public status page, more incident
sources, and trends by sector and threat actor.

## Principles

- **Provenance on everything.** Every fact links to its source, crawl time, and confidence score.
- **Claimed vs. confirmed.** Leak-site claims are labeled as claims until corroborated.
- **Correctable.** Anyone can request a correction or takedown through a [published process](CORRECTIONS.md).
- **Open source throughout.** Every component in the stack is OSI-licensed.
- **Standards-based.** The data model follows STIX 2.1.
- **Lean first.** A component is added only when a real need requires it, and the reason is recorded in an [ADR](docs/adr/).

## Documentation

| Doc | What's in it |
| --- | --- |
| [Visual tour](docs/OVERVIEW.md) | The project in diagrams and plain language: what it does, how it works, the roadmap |
| [Project brief](docs/PROJECT_BRIEF.md) | Why this exists — scope and constraints |
| [Architecture](docs/ARCHITECTURE.md) | Every component: what it does, can do, and why it's there |
| [Roadmap](docs/ROADMAP.md) | Phases, deliverables, and phase gates |
| [Development](docs/DEVELOPMENT.md) | Runtime profiles and environment setup |
| [Self-hosting](docs/SELF_HOSTING.md) | Running the stack on a server, with backups and alerts |
| [Data policy](docs/DATA_POLICY.md) | What we collect, what we never collect, claim status |
| [Corrections](CORRECTIONS.md) | How to request a correction or takedown, and response targets |
| [Decision records](docs/adr/) | Why the architecture looks the way it does |
| [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) | How to contribute; how to report a vulnerability |

## Status

Live at <https://cl.kuricove.com/>, with the API at `/api` and downloads under `/files`. Phase 1 (security vendors' flaws in CISA KEV, SEC incident filings) and Phase 2 (data quality and depth: name matching, more sources, vendor and organization profiles) are complete. Phase 3 (interoperability and supply-chain security) is under way. See the [roadmap](docs/ROADMAP.md).

## Verify the images

Every commit on `main` publishes three images, `api`, `job`, and `caddy`, for amd64 and arm64:
`ghcr.io/csp4z/compromise-ledger-<image>:sha-<commit>` (and `:main` for the newest). Each is
signed by the project's release workflow, with a signed SBOM and SLSA build provenance. To check
one with [cosign](https://docs.sigstore.dev/cosign/system_config/installation/) (version 3 or
later):

```sh
image=ghcr.io/csp4z/compromise-ledger-api:main
identity=https://github.com/csp4z/compromise-ledger/.github/workflows/release.yml@refs/heads/main
issuer=https://token.actions.githubusercontent.com

# The signature: built by this repository's release workflow, from main.
cosign verify --certificate-identity "$identity" --certificate-oidc-issuer "$issuer" "$image"

# The SBOM (SPDX, made by Syft), signed by the same workflow. The output is a signed envelope;
# jq takes the SBOM out of it.
cosign verify-attestation --type spdxjson --certificate-identity "$identity" \
  --certificate-oidc-issuer "$issuer" "$image" \
  | jq '.payload | @base64d | fromjson | .predicate' > sbom.spdx.json

# The SLSA build provenance: the commit and workflow run that built it (needs the GitHub CLI).
gh attestation verify "oci://$image" --repo csp4z/compromise-ledger
```

The signature and provenance cover both architectures. The SBOM lists the contents of the amd64
image; the arm64 one is built from the same Dockerfile and lock files.

A self-hosted server checks the signature itself: `make deploy` refuses an image whose signature
doesn't name the release workflow ([self-hosting](docs/SELF_HOSTING.md)).

## License

- **Code:** [Apache License 2.0](LICENSE)
- **Data** (published exports and `data/seeds/`): [Creative Commons Attribution 4.0](LICENSE-DATA). Upstream sources keep their own terms, which are recorded in each record's provenance.
