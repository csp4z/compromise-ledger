# Compromise Ledger

An open dataset and website about **security vendors whose own products get exploited** and
**organizations that have been attacked**. Live at **<https://cl.kuricove.com/>**.

It stores only public records and metadata about them, each linked to its source with a confidence
score. It never holds leaked files or stolen data.

**New here? Take the [visual tour](docs/OVERVIEW.md)**: what the project does and how it works, in
diagrams and plain language.

## What it offers

- **Security vendors in CISA KEV:** which vendors' own products are known to be exploited, how fast,
  how often by ransomware, and what share of their CVEs that is.
- **Risk signals:** CISA's SSVC assessment of each flaw, its EPSS score on the day before it was
  listed, and the vendor's CVSS score against NVD's.
- **Incidents disclosed to the SEC:** a timeline of 8-K cybersecurity filings (Items 1.05 and 8.01).
- **Breach notices:** how long organizations take to notice and report a breach, from Washington
  State filings (statistics only).
- **Profiles** of each vendor and each company with an SEC-disclosed incident.

| Use the data | Where |
|---|---|
| Parquet, CSV, and JSON downloads, with checksums | [Data page](https://cl.kuricove.com/data) |
| Read-only REST API | [API docs](https://cl.kuricove.com/api/docs) |
| STIX 2.1 bundle and TAXII 2.1 feed, for tools such as OpenCTI | [STIX.md](docs/STIX.md) |

## Principles

- **Provenance on everything.** Every fact has a source, a crawl time, and a confidence score.
- **Claims are labelled as claims** until a better source confirms them.
- **Correctable.** Anyone can [request a correction or removal](CORRECTIONS.md).
- **Open source throughout.** Every component has an OSI-approved license.
- **Lean first.** A component is added only when something needs it, and the reason is
  [written down](docs/adr/).

## Documentation

| Doc | What's in it |
| --- | --- |
| [Visual tour](docs/OVERVIEW.md) | The project in diagrams and plain language |
| [Project brief](docs/PROJECT_BRIEF.md) | Goals, scope, and constraints |
| [Roadmap](docs/ROADMAP.md) | Phases, their gates, and what comes next |
| [Architecture](docs/ARCHITECTURE.md) | What runs today and what is planned |
| [Development](docs/DEVELOPMENT.md) | Setup, commands, and settings |
| [Self-hosting](docs/SELF_HOSTING.md) | Running the stack on a server |
| [STIX and TAXII](docs/STIX.md) | Subscribing to the feed, and how the data maps to STIX |
| [Data policy](docs/DATA_POLICY.md) | What is collected, what never is, and what each status means |
| [Corrections](CORRECTIONS.md) | How to request a change, and what happens next |
| [Decision records](docs/adr/) | Why the architecture looks the way it does |
| [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) | How to contribute; how to report a vulnerability |

## Verify the images

Every commit on `main` publishes three images, `api`, `job`, and `caddy`, for amd64 and arm64, as
`ghcr.io/csp4z/compromise-ledger-<image>:sha-<commit>` (and `:main` for the newest). Each is signed
by the release workflow and has a signed SBOM and SLSA build provenance. To check one with
[cosign](https://docs.sigstore.dev/cosign/system_config/installation/) 3 or later:

```sh
image=ghcr.io/csp4z/compromise-ledger-api:main
identity=https://github.com/csp4z/compromise-ledger/.github/workflows/release.yml@refs/heads/main
issuer=https://token.actions.githubusercontent.com

# The signature: built by this repository's release workflow, from main.
cosign verify --certificate-identity "$identity" --certificate-oidc-issuer "$issuer" "$image"

# The SBOM (SPDX), signed by the same workflow. jq takes it out of its signed envelope.
cosign verify-attestation --type spdxjson --certificate-identity "$identity" \
  --certificate-oidc-issuer "$issuer" "$image" \
  | jq '.payload | @base64d | fromjson | .predicate' > sbom.spdx.json

# The SLSA build provenance: the commit and workflow run that built it (needs the GitHub CLI).
gh attestation verify "oci://$image" --repo csp4z/compromise-ledger
```

The signature and provenance cover both architectures; the SBOM lists the amd64 image.
A server running `make deploy` checks the signatures itself.

## License

- **Code:** [Apache License 2.0](LICENSE)
- **Data** (published exports and `data/seeds/`): [Creative Commons Attribution 4.0](LICENSE-DATA).
  Upstream sources keep their own terms, recorded with each record.
