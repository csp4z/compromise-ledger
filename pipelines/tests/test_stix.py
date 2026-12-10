"""The STIX bundle, built from the committed sample export (real published data)."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import jsonschema
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from ledger_pipelines.stix import INPUTS, build_bundle
from ledger_schemas import make_id
from ledger_schemas.jsonschema import DEFAULT_OUT_DIR
from stix2validator import ValidationOptions, validate_instance

SAMPLE = Path(__file__).parents[2] / "tests" / "sample-exports"

Objects = list[dict[str, Any]]


@pytest.fixture(scope="module")
def gold() -> dict[str, pa.Table]:
    return {name: pq.read_table(SAMPLE / f"{name}.parquet") for name in INPUTS}


@pytest.fixture(scope="module")
def bundle(gold: dict[str, pa.Table]) -> dict[str, Any]:
    return build_bundle(gold)


def of_type(bundle: dict[str, Any], stix_type: str) -> Objects:
    return [o for o in bundle["objects"] if o["type"] == stix_type]


def extension(bundle: dict[str, Any], obj: dict[str, Any], name: str) -> dict[str, Any]:
    (definition,) = (o for o in of_type(bundle, "extension-definition") if o["name"].endswith(name))
    return obj["extensions"][definition["id"]]


def test_bundle_is_valid_stix(bundle: dict[str, Any]) -> None:
    result = validate_instance(bundle, ValidationOptions(version="2.1"))
    assert result.is_valid, "\n".join(str(e) for e in result.errors[:5])
    counts = {t: len(of_type(bundle, t)) for t in ("vulnerability", "software", "incident")}
    assert all(counts.values()), counts


def test_references_resolve_inside_the_bundle(bundle: dict[str, Any]) -> None:
    ids = [o["id"] for o in bundle["objects"]]
    assert len(ids) == len(set(ids))
    for obj in bundle["objects"]:
        refs = [v for k, v in obj.items() if k.endswith("_ref")]
        refs += obj.get("object_marking_refs", [])
        assert set(refs) <= set(ids), obj["id"]


def test_extensions_match_their_published_schemas(bundle: dict[str, Any]) -> None:
    validators = {
        d["id"]: jsonschema.Draft202012Validator(
            json.loads((DEFAULT_OUT_DIR / d["schema"].rsplit("/", 1)[1]).read_text("utf-8"))
        )
        for d in of_type(bundle, "extension-definition")
    }
    for obj in bundle["objects"]:
        for definition, content in obj.get("extensions", {}).items():
            validators[definition].validate(content)


def test_every_fact_carries_provenance(bundle: dict[str, Any]) -> None:
    project = make_id("identity", "project", "compromise-ledger")
    for obj in bundle["objects"]:
        if obj["type"] in ("marking-definition", "extension-definition") or obj["id"] == project:
            continue
        provenance = extension(bundle, obj, "provenance")
        assert provenance["source_urls"] and provenance["raw_document_ids"]


def test_same_tables_give_the_same_bundle(
    gold: dict[str, pa.Table], bundle: dict[str, Any]
) -> None:
    assert json.dumps(build_bundle(gold)) == json.dumps(bundle)


def test_a_suppliers_breach_never_targets_the_filer(bundle: dict[str, Any]) -> None:
    links = {r["source_ref"]: r["relationship_type"] for r in of_type(bundle, "relationship")}
    seen = set()
    for incident in of_type(bundle, "incident"):
        via_third_party = extension(bundle, incident, "incident")["via_third_party"]
        assert links[incident["id"]] == ("related-to" if via_third_party else "targets")
        seen.add(via_third_party)
    assert seen == {True, False}


def test_cve_ids_are_external_ids_of_cve_references_only(bundle: dict[str, Any]) -> None:
    advisories = 0
    for vulnerability in of_type(bundle, "vulnerability"):
        for ref in vulnerability["external_references"]:
            advisories += ref["source_name"].endswith(" advisory")
            assert (ref["source_name"] == "cve") == ref.get("external_id", "").startswith("CVE-")
    assert advisories  # Palo Alto Networks names advisories after CVEs


def test_a_correction_makes_a_new_version(
    gold: dict[str, pa.Table], bundle: dict[str, Any]
) -> None:
    before = {o["id"]: o.get("modified") for o in bundle["objects"]}
    (incident, organization) = (
        gold["incidents"].column(c)[0].as_py() for c in ("incident_id", "organization_id")
    )
    decided = datetime.now(UTC) + timedelta(days=1)
    row = dict.fromkeys(gold["corrections_log"].column_names)
    row |= {"target_id": organization, "decided_at": decided}
    log = pa.Table.from_pylist([row], schema=gold["corrections_log"].schema)
    after = build_bundle(gold | {"corrections_log": log})
    changed = {o["id"] for o in after["objects"] if o.get("modified") != before[o["id"]]}
    # An incident's name includes the organization's, so it changes too.
    assert {incident, organization} <= changed
    assert {i.partition("--")[0] for i in changed} == {"identity", "incident"}
