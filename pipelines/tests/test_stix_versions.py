"""Which STIX objects get a new version, and when (ADR 0010)."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

from ledger_pipelines.stix_versions import TICK, bundle, publish
from ledger_schemas import StixVersion, make_id
from ledger_schemas.stix import EXTENSIONS

DAY = timedelta(days=1)
T0 = datetime(2026, 12, 11, 4, 40, tzinfo=UTC)
PROVENANCE = next(info.id for info in EXTENSIONS if info.key == "stix_provenance_extension")
PROJECT = make_id("identity", "project", "compromise-ledger")

Objects = list[dict[str, Any]]


def thing(stix_type: str, key: str, crawled: str = "2026-12-11", **fields: Any) -> dict[str, Any]:
    obj: dict[str, Any] = {
        "type": stix_type,
        "spec_version": "2.1",
        "id": make_id(stix_type, key),
        "created_by_ref": PROJECT,
        "created": "2026-01-02T00:00:00.000Z",
        **({} if stix_type == "relationship" else {"name": key}),
        **fields,
        "extensions": {
            PROVENANCE: {"crawled_at": f"{crawled}T04:30:00Z", "raw_document_ids": [crawled]}
        },
    }
    if stix_type == "software":
        del obj["created"], obj["created_by_ref"]
    return obj


def link(kind: str, source: dict[str, Any], target: dict[str, Any]) -> dict[str, Any]:
    refs = {"relationship_type": kind, "source_ref": source["id"], "target_ref": target["id"]}
    return thing("relationship", f"{kind} {source['id']} {target['id']}", **refs)


VENDOR = thing("identity", "Vendor")
PRODUCT = thing("software", "Product")
FLAW = thing("vulnerability", "CVE-2026-0001")
COMPANY = thing("identity", "Company")
INCIDENT = thing("incident", "Incident")
MADE_BY = link("related-to", PRODUCT, VENDOR)
HAS = link("has", PRODUCT, FLAW)
TARGETS = link("targets", INCIDENT, COMPANY)
ALL = [VENDOR, PRODUCT, FLAW, COMPANY, INCIDENT, MADE_BY, HAS, TARGETS]


def run(
    objects: Objects, previous: list[StixVersion], days: int, *suppressed: str
) -> dict[str, StixVersion]:
    rows = publish(objects, previous, suppressed=suppressed, at=T0 + days * DAY)
    assert [r.date_added for r in rows] == sorted({r.date_added for r in rows})
    return {r.object_id: r for r in rows}


def without(*gone: dict[str, Any]) -> Objects:
    return [o for o in ALL if o not in gone]


def test_dates_are_unique_whole_milliseconds_in_dependency_order() -> None:
    rows = publish(ALL, [], suppressed=[], at=T0 + timedelta(microseconds=1234))
    assert [r.object_id for r in rows] == [o["id"] for o in ALL]
    assert rows[0].date_added == T0 + TICK
    assert all(r.date_added.microsecond % 1000 == 0 for r in rows)


def test_refetching_the_same_fact_is_not_a_new_version() -> None:
    first = run(ALL, [], 0)
    refetched = thing("vulnerability", "CVE-2026-0001", crawled="2026-12-12")
    second = run([refetched if o is FLAW else o for o in ALL], list(first.values()), 1)
    assert second == first


def test_a_change_is_a_new_version_with_the_same_created() -> None:
    first = run(ALL, [], 0)
    changed = thing("vulnerability", "CVE-2026-0001", description="More is known.")
    changed["created"] = "2026-03-04T00:00:00.000Z"
    second = run([changed if o is FLAW else o for o in ALL], list(first.values()), 1)
    new, old = (json.loads(rows[FLAW["id"]].object) for rows in (second, first))
    assert new["created"] == old["created"]
    assert new["modified"] > old["modified"]
    assert second[FLAW["id"]].date_added > max(r.date_added for r in first.values())
    assert {i for i in first if second[i] != first[i]} == {FLAW["id"]}


def test_new_versions_come_after_all_earlier_ones_even_if_the_clock_goes_back() -> None:
    first = run(ALL[:-1], [], 2)
    second = run(ALL, list(first.values()), 0)
    assert second[TARGETS["id"]].date_added == max(r.date_added for r in first.values()) + TICK


def test_suppressing_an_organization_revokes_its_incidents() -> None:
    first = run(ALL, [], 0)
    second = run(without(COMPANY, INCIDENT, TARGETS), list(first.values()), 1, COMPANY["id"])
    assert {i for i, r in second.items() if r.revoked} == {
        COMPANY["id"],
        INCIDENT["id"],
        TARGETS["id"],
    }
    stub = json.loads(second[INCIDENT["id"]].object)
    assert stub["revoked"] is True and stub["name"].startswith("Withdrawn record ")
    assert stub["name"] != json.loads(second[COMPANY["id"]].object)["name"]
    assert stub["description"].startswith("Withdrawn from")
    assert "extensions" not in stub and stub["modified"] > stub["created"]
    assert INCIDENT["id"] not in bundle(second.values())


def test_suppressing_a_vendor_drops_its_products_but_not_their_flaws() -> None:
    first = run(ALL, [], 0)
    remaining = without(VENDOR, PRODUCT, MADE_BY, HAS)
    second = run(remaining, list(first.values()), 1, VENDOR["id"])
    assert {i for i, r in second.items() if r.revoked} == {VENDOR["id"], MADE_BY["id"], HAS["id"]}
    assert PRODUCT["id"] not in second  # STIX has no way to revoke software
    assert second[FLAW["id"]] == first[FLAW["id"]]


def test_an_object_missing_for_another_reason_is_not_revoked() -> None:
    first = run(ALL, [], 0)
    second = run(without(HAS), list(first.values()), 1, COMPANY["id"])
    assert HAS["id"] not in second
    assert not any(r.revoked for r in second.values())
    third = run(ALL, list(second.values()), 2)
    assert third[HAS["id"]].date_added > first[HAS["id"]].date_added


def test_revoking_is_permanent() -> None:
    first = run(ALL, [], 0)
    second = run(without(HAS), list(first.values()), 1, HAS["id"])
    assert second[HAS["id"]].revoked
    assert run(ALL, list(second.values()), 2) == second
