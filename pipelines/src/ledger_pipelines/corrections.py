"""Loads accepted corrections from ``data/corrections/corrections.csv`` and applies them to silver
tables before anything is built from them."""

import csv
import io
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pyarrow as pa
from ledger_schemas import Correction
from pydantic import ValidationError

from ledger_pipelines.arrow import to_table
from ledger_pipelines.gold import build_gold
from ledger_pipelines.lakehouse import TABLES

COLUMNS = [
    "request_ref",
    "target_id",
    "action",
    "amend_field",
    "amend_value",
    "reason",
    "decided_at",
    "public_note",
]


class CorrectionsFileError(ValueError):
    """The corrections file is malformed. The message names the line."""


def load_corrections(path: Path) -> list[Correction]:
    """Read and validate the corrections file. Empty cells are unset fields."""
    reader = csv.DictReader(io.StringIO(path.read_text(encoding="utf-8")))
    if reader.fieldnames != COLUMNS:
        raise CorrectionsFileError(
            f"{path.name}: expected columns {COLUMNS}, got {reader.fieldnames}"
        )
    corrections: list[Correction] = []
    seen: set[str] = set()
    for line, row in enumerate(reader, start=2):
        try:
            correction = Correction.model_validate({k: v for k, v in row.items() if v})
            if correction.amend_value is not None:
                json.loads(correction.amend_value)
        except (ValidationError, json.JSONDecodeError) as exc:
            raise CorrectionsFileError(f"{path.name} line {line}: {exc}") from exc
        if correction.id in seen:
            raise CorrectionsFileError(f"{path.name} line {line}: duplicate correction")
        seen.add(correction.id)
        corrections.append(correction)
    return corrections


def _suppressed_ids(tables: Mapping[str, pa.Table], corrections: Sequence[Correction]) -> set[str]:
    """Targets of suppressions, plus what depends on them: a vendor's products. (An
    organization's incidents refer to it directly, so ``_keep`` drops them.)"""
    ids = {c.target_id for c in corrections if c.action == "suppress"}
    for filings in suppressed_filings(tables, corrections).values():
        ids.update(filings)
    products = tables.get("silver.products")
    if products is not None and ids:
        for row in products.select(["id", "vendor_id"]).to_pylist():
            if row["vendor_id"] in ids:
                ids.add(row["id"])
    return ids


def _keep(name: str, row: Mapping[str, Any], suppressed: set[str]) -> bool:
    refs = [
        row.get(k) for k in ("id", "vulnerability_id", "vendor_id", "organization_id", "target_id")
    ]
    if name == "silver.relationships":
        refs += [row["source_ref"], row["target_ref"]]
    return not any(ref in suppressed for ref in refs if ref is not None)


def _amend(
    name: str, rows: list[dict[str, Any]], amends: Sequence[Correction]
) -> list[dict[str, Any]]:
    """``rows`` of table ``name`` with each amendment made, in the order given."""
    model = TABLES[name]
    for amend in amends:
        field, value = amend.amend_field, amend.amend_value
        if field is None or value is None:  # guaranteed by the model; narrows the types
            raise ValueError(f"{amend.id}: amend without a field and value")
        for i, row in enumerate(rows):
            if row.get("id") == amend.target_id:
                if field not in row:
                    raise ValueError(f"{amend.id}: {name} has no field {field!r}")
                updated = {**row, field: json.loads(value)}
                rows[i] = model.model_validate(updated).model_dump()
    return rows


def _amends(corrections: Sequence[Correction]) -> list[Correction]:
    return sorted((c for c in corrections if c.action == "amend"), key=lambda c: c.decided_at)


def suppressed_filings(
    tables: Mapping[str, pa.Table], corrections: Sequence[Correction]
) -> dict[str, list[str]]:
    """The SEC filings each suppression removes, by correction ID.

    A published incident's ID is its first filing's ID. Suppressing that one filing would only
    regroup the others as a new incident, so suppressing an incident's ID removes every filing
    grouped with it, including ones filed later. Any other filing's ID removes that filing.

    The gold SQL decides the grouping. Suppressions are taken in the order they were decided,
    because an earlier one can change which filing an incident starts with.
    """
    incidents = tables.get("silver.incidents")
    if incidents is None:
        return {}
    known = set(incidents.column("id").to_pylist())
    suppressions = sorted(
        (c for c in corrections if c.action == "suppress" and c.target_id in known),
        key=lambda c: c.decided_at,
    )
    if not suppressions:
        return {}
    context = {
        name: tables.get(name, to_table(TABLES[name], []))
        for name in ("silver.organizations", "silver.third_party_incidents", "silver.corrections")
    }
    rows = _amend("silver.incidents", incidents.to_pylist(), _amends(corrections))
    removed: dict[str, list[str]] = {}
    for correction in suppressions:
        published = context | {
            "silver.incidents": pa.Table.from_pylist(rows, schema=incidents.schema)
        }
        grouped = build_gold(published, only="incident_filings")["incident_filings"].to_pylist()
        filings = {r["filing_id"] for r in grouped if r["incident_id"] == correction.target_id}
        filings.add(correction.target_id)
        removed[correction.id] = sorted(filings)
        rows = [r for r in rows if r["id"] not in filings]
    return removed


def apply_corrections(
    tables: Mapping[str, pa.Table], corrections: Sequence[Correction]
) -> dict[str, pa.Table]:
    """Return corrected copies of ``tables``.

    ``suppress`` removes the target and every row that refers to it, and for an incident every
    filing in it (``suppressed_filings``). ``amend`` sets one field on every row with the target's
    ID; the row is re-validated, so an amend can't change a natural key (that is a suppression
    plus a new record) or break the schema. ``dispute`` changes no row: the gold SQL adds its
    mark.
    """
    suppressed = _suppressed_ids(tables, corrections)
    amends = _amends(corrections)
    corrected: dict[str, pa.Table] = {}
    for name, table in tables.items():
        if not suppressed and not amends:
            corrected[name] = table
            continue
        rows = [r for r in table.to_pylist() if _keep(name, r, suppressed)]
        rows = _amend(name, rows, amends)
        corrected[name] = pa.Table.from_pylist(rows, schema=table.schema)
    return corrected
