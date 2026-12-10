# Architecture decision records

Each significant decision is recorded as a short ADR (context → decision → consequences).
New ADRs copy the structure of an existing one and take the next number. An accepted ADR is
never rewritten: it is superseded by a new one that links back to it.

| ADR | Title | Status |
|---|---|---|
| [0001](0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](0002-small-stack-and-component-triggers.md) | Small stack and component triggers | Accepted |
| [0003](0003-iceberg-with-sql-catalog.md) | Apache Iceberg with a SQL catalog | Accepted |
| [0004](0004-stix-aligned-columnar-model.md) | STIX-aligned columnar model with deterministic IDs | Accepted |
| [0005](0005-sveltekit-static-frontend.md) | SvelteKit, prerendered from the gold exports | Accepted |
| [0006](0006-snapshot-retention.md) | Seven days of table history | Accepted |
| [0007](0007-dagster-trigger-after-declared-source-order.md) | Dagster runs the daily pipeline | Accepted |
| [0008](0008-rule-based-name-grouping-before-probabilistic-linkage.md) | Group organization names by rule; probabilistic linkage waits for richer records | Accepted |
| [0009](0009-keep-extracted-facts-for-copyrighted-documents.md) | Keep extracted facts, not the raw body, for copyrighted documents | Accepted |
| [0010](0010-published-stix-versions.md) | Remember the published STIX versions | Accepted |
