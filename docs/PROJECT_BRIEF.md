# Project brief

Compromise Ledger is an open reference dataset and website about security incidents and flaws in
security vendors' products.

## Goals

1. **Insight:** a clear, sourced view of incidents and vendor product flaws, and the trends across them.
2. **Openness:** open data, open source, and open standards (STIX 2.1, TAXII 2.1), so the dataset can
   be inspected, reused, and integrated into other tools.
3. **Engineering quality:** a reference implementation of a modern, open-source data platform, with a
   lakehouse, event-driven pipelines, portable deployment, and strong supply-chain security.

It succeeds if the public site stays useful and updates itself, others download, cite, and integrate
the data, and the code is tested, documented, and easy to run from a fresh clone.

## Scope

**In scope**

- Organizations that have suffered cyber attacks: incidents, dates, claimed or attributed threat
  actors, and sources.
- Security vendors whose own products had security issues: advisories, CVEs, and known exploitation.
- Trend analysis and visualization, with the data downloadable and its sources cited.

**Out of scope**

- Leaked data, dumps, or stolen files of any kind.
- Personal information about individuals affected by breaches.
- Attribution beyond what sources state.

**Sources.** Today: CISA KEV, NVD, the CVE List, EPSS, vendor advisories (CSAF), SEC 8-K filings, and
Washington State breach notices. Possible later: OSV, MITRE ATT&CK, other states' notices, security
news, and, in Phase 3, the metadata of ransomware leak-site listings.

## Constraints

- **Open source only (OSI-approved),** which rules out source-available tools: OpenTofu rather than
  Terraform, OpenBao rather than Vault, Kafka or NATS rather than Redpanda, Valkey rather than Redis,
  SeaweedFS or Garage rather than MinIO.
- **Lakehouse-centric.** Apache Iceberg is the source of truth, not a relational database.
- **Extensible.** New crawlers, enrichment steps, stores, and views plug in without changing existing
  components.
- **Portable.** Storage, transport, and search sit behind interfaces chosen by a
  [runtime profile](DEVELOPMENT.md#runtime-profiles), so the same code runs on a laptop, a single
  server, or Kubernetes.
- **Lean first.** A component is added only when a real need requires it
  ([ADR 0002](adr/0002-small-stack-and-component-triggers.md)).
- **Ethical by design.** Metadata only, provenance on every fact, claims labelled as claims, and a
  published corrections process ([DATA_POLICY.md](DATA_POLICY.md)).

## A note on scale

The data is small: NVD holds roughly 300,000 CVEs, KEV about 1,800 entries, and leak-site listings run
to tens of thousands a year. All of it fits in DuckDB on a laptop. The lakehouse is here for what it
provides (versioned history, schema evolution, rebuildable outputs, portability) and as a reference
implementation, not because of data volume.
