# Development

## Getting started

You need:

- [uv](https://docs.astral.sh/uv/), which also installs the right Python (3.13 for development; 3.12 is
  the minimum).
- Node 24 and [pnpm](https://pnpm.io/) for the website (`corepack enable` installs the pinned pnpm).
- Docker, Colima, or Podman, only to run the container stack.

```sh
git clone https://github.com/csp4z/compromise-ledger.git
cd compromise-ledger
make dev     # install the Python workspace and the git hooks
make check   # lint, type check, and tests: what CI runs on the Python code
```

`make` with no target lists every command. An 8 GB laptop is enough.

## Repository layout

```
/crawlers          crawler SDK (/crawlers/sdk) and one package per source
/pipelines         parsing, name matching, exports; gold tables as SQL files
/schemas           STIX-aligned data contracts (versioned)
/orchestration     Dagster definitions for the daily pipeline
/api               FastAPI service (REST, TAXII 2.1)
/web               SvelteKit site, prerendered from the exports
/data/seeds        curated reference data (vendors, aliases, third-party incidents)
/data/corrections  accepted correction requests
/deploy            Dockerfile, Compose stack, deploy scripts, Dagster settings
/tests             sample exports and the name-matching measurement
/docs              documentation and decision records (/docs/adr)
```

The Python code is a [uv workspace](https://docs.astral.sh/uv/concepts/projects/workspaces/) whose
packages share one lockfile. Python and npm packages must be at least 14 days old (`exclude-newer`,
`minimumReleaseAge`), which limits exposure to compromised fresh releases.

## Running the pipeline

```sh
uv run ledger sources            # registered crawlers in run order, with licenses
uv run ledger crawl cisa-kev     # fetch into raw blobs + bronze.raw_documents
uv run ledger parse cisa-kev     # stored documents -> silver tables
uv run ledger resolve            # vendor names -> data/seeds/ vendors; rebuild products
uv run ledger build gold         # apply corrections, then pipelines/sql/gold/ -> gold.*
uv run ledger export             # rebuild gold, write files + datasets.json to .lake/exports/
uv run ledger check              # health checks; --notify also sends alerts
uv run ledger maintain           # expire table history older than 7 days
uv run ledger run daily          # crawl to export for every source, then check and alert
make dagster                     # the same pipeline in Dagster, UI on http://127.0.0.1:3000
```

Data goes under `.lake/` (git-ignored). Delete it to start over; everything is fetched again from the
sources.

- **One writer at a time.** Commands that write take a lock, because the SQLite catalog allows one
  writer. A second one exits with code 75 and changes nothing.
- **Health checks** fail a source when its latest crawl or parse failed, skipped items, or returned
  nothing; when it yielded less than half its previous records; or when its last good crawl is older
  than `CrawlerMeta.max_age_hours` (default 36).

### Settings

| Variable | Default | Purpose |
| --- | --- | --- |
| `CL_PROFILE` | `lite` | Backend defaults ([below](#runtime-profiles)) |
| `CL_DATA_DIR` | `.lake` | Local data directory |
| `CL_STORAGE` | per profile | `local` or `s3` (S3 is not implemented yet) |
| `CL_CATALOG_URI` | `sqlite:///<data dir>/catalog.db` | Iceberg SQL catalog |
| `CL_WAREHOUSE` | `file://<data dir>/warehouse` | Iceberg warehouse location |
| `CL_CRAWLER_CONTACT` | `contact5@kuricove.com` | Contact in the crawler User-Agent |
| `CL_SEEDS_DIR` | `data/seeds` | Curated seed data (run from the repo root) |
| `CL_CORRECTIONS_FILE` | `data/corrections/corrections.csv` | Accepted corrections |
| `CL_EXPORTS_DIR` | `<data dir>/exports` | Export files and `datasets.json` |
| `CL_API_HOST`, `CL_API_PORT` | `127.0.0.1`, `8000` | Where `make api` listens |
| `CL_NTFY_URL` | unset | ntfy topic URL for failure alerts (secret) |
| `CL_HEALTHCHECKS_URL` | unset | healthchecks.io ping URL (secret) |
| `CL_GITHUB_TOKEN` | unset | Opens or comments on a `crawler-broken` issue (secret; needs Issues write) |
| `CL_GITHUB_REPO` | `csp4z/compromise-ledger` | Repository for those issues |

Keep secrets in a local `.env` or a SOPS-encrypted file, never in Git.

## The API and the site

Both read the exports (`.lake/exports/`, or `CL_EXPORTS_DIR`), never the lakehouse.

```sh
make api                                        # http://127.0.0.1:8000, OpenAPI docs at /docs
make web                                        # static site in web/build/
cd web && pnpm dev                              # live-reloading site on http://localhost:5173
cd web && CL_EXPORTS_DIR=../tests/sample-exports pnpm build   # without local data
```

`pnpm build` copies the exports into the site under `/files/` and refuses any file whose checksum
doesn't match `datasets.json`.

## The container stack

`make up` builds the images and starts the stack with Docker Compose: Caddy (the site, and the API
under `/api`), the API, and Dagster, which runs the daily pipeline. `make logs` follows the logs, and
`make down` stops everything but keeps the data. The first start collects everything, which takes about
90 minutes; the API and an empty site are up before that. Server setup is in [SELF_HOSTING.md](SELF_HOSTING.md).

- **Settings** are in `deploy/compose/.env` (copy `.env.example`). Set `CL_HTTP_PORT` and
  `CL_HTTPS_PORT` there if 80 and 443 are taken.
- **Certificate warning:** with the default `CL_DOMAIN=localhost`, Caddy signs its own certificate.
- **Colima:** give its VM 3–4 GB of memory, and keep the checkout under your home folder, the only one
  it shares with the VM. `colima stop` frees the memory.

## Scheduling on macOS

To collect data daily on a Mac without containers, use launchd:

```sh
make schedule                      # daily at 21:30 local; CL_DAILY_HOUR=6 make schedule to change
deploy/launchd/install.sh run      # run now
deploy/launchd/install.sh status   # loaded? last exit code?
make unschedule                    # remove it
```

It runs `ledger run daily` against `.lake/`, logs to `.lake/logs/daily.log`, and catches up on waking
if the Mac was asleep.

## Testing

Tests never touch the network. Each parser is tested against recorded responses in its package's
`fixtures/`. When an upstream format changes, refresh the fixture, fix the parser, and add a regression
test.

## Runtime profiles

Storage, transport, and search sit behind small interfaces, and a profile (`CL_PROFILE`) picks the
backend for each. Changing one is configuration, never a code change, and each can be overridden on its
own.

**Only `lite` works today**, and the public server runs it, with Dagster for orchestration. The other
two are the plan, filled in as the [roadmap](ROADMAP.md) reaches them.

| Concern | `lite` | `standard` (planned) | `full` (planned) |
| --- | --- | --- | --- |
| Intended for | A laptop or a small server | A larger single server | Kubernetes in the cloud |
| Iceberg catalog | SQLite | Lakekeeper | Lakekeeper |
| Object storage | Local disk | SeaweedFS | S3 |
| Analytics | DuckDB | ClickHouse | ClickHouse |
| Search | DuckDB full-text search | DuckDB full-text search | OpenSearch |
| Events | Bronze Iceberg table | NATS JetStream | Kafka (Strimzi) |
| Secrets | SOPS + age | OpenBao | OpenBao |
| Runtime | Docker Compose | Docker Compose or k3s | Kubernetes via Helm |
| Memory | 4 GB for containers | 16 GB | 32 GB, or a cluster |

`full` is meant to be temporary: created on demand with OpenTofu, loaded from the lakehouse, and torn
down by a scheduled workflow when it expires.
