# Corrections

`corrections.csv` holds every accepted correction request ([CORRECTIONS.md](../../CORRECTIONS.md)).
It is loaded into `silver.corrections` and applied before every gold build, so a correction
reaches the API, the site, and the downloads with the next daily run after it is deployed.
Changes go through a reviewed commit, like the seed data.

| Column | Meaning |
|---|---|
| `request_ref` | `github#<issue>` for a public request, `private#<case>` for an emailed one. Never the requester's name or address. |
| `target_id` | The record's ID, as in the downloads (`vulnerability--…`, `identity--…`, `incident--…`). |
| `action` | `suppress` removes the record and every row that refers to it (a vendor's products, an organization's incidents, all of an incident's filings). `amend` sets one field. `dispute` keeps the record published, marked as disputed. |
| `amend_field`, `amend_value` | For `amend` only: the field, and its new value as JSON (`"known"` with the quotes, `true`, `null`). In the CSV, a JSON string is written `"""known"""`. |
| `reason` | `inaccurate`, `outdated`, `misattributed`, `disputed`, `retracted`, or `out-of-policy`. |
| `decided_at` | When the request was decided, in UTC (`2026-10-28T12:00:00Z`). |
| `public_note` | Shown in the public changelog, and with the record while it is disputed. Required for `dispute`, otherwise optional. Must not repeat removed content. |

## Adding a correction

1. Add the row and run `uv run ledger corrections`. It validates the file and lists the table
   each target is in; a target that matches no record is reported as `NOT FOUND`. For an
   incident it also lists every SEC filing the removal takes out: check them before committing.
2. Run `make check` (it validates the committed file), commit, and deploy.
3. Reply on the issue with the outcome.

The public changelog is the `corrections_log` download: each correction's record ID, action,
field, reason, date, and note, without amended values.

## Marking a record as disputed

Use `dispute` with the reason `disputed` while a request about a government or regulatory record is
reviewed ([CORRECTIONS.md](../../CORRECTIONS.md#what-happens-next)). It works on incidents (or one of
their filings) and CVEs, and the record still counts in the totals. The mark reaches the site, the
API and downloads (`disputed`, `dispute_note`), and the STIX feed.

Write `public_note` as one neutral sentence on what is contested and by whom, without personal
details. Once the request is decided, replace the row with the outcome (`suppress` or `amend`), or
delete it if the record stands. The Git history keeps the earlier row.

## Removing an incident or one filing

An incident's ID is the ID of its first SEC filing, and later filings about it are grouped with it.

- **The incident's ID** removes the whole incident: every filing grouped with it, and any filing
  that joins it later. That includes a new 8-K within 90 days of the last one, so check
  `uv run ledger corrections` again if the company files again.
- **Any other filing's ID** (`filing_id` in the `incident_filings` download) removes only that filing.
- **Only the first filing** can't be removed on its own, because it shares the incident's ID.

## What a removal reaches

- **Gold, the API, and downloads:** the record is gone from the next build. Gold tables keep no
  history (each build replaces them with their files), so it can't be reached through older
  snapshots either.
- **Bronze and silver:** keep the source data, so each decision can be audited. Neither is
  published.
- **Backups:** the nightly archives hold the earlier data until they rotate out: 7 days on the
  server, and up to 30 days for off-server copies.
- A removal because the source data itself is out of policy (for example, it names a person)
  also needs that data purged from bronze and silver by hand. No current source collects such
  data.
