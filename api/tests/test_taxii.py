import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from ledger_api.app import create_app
from ledger_api.taxii import COLLECTION_ID, MEDIA_TYPE

SAMPLE = Path(__file__).parents[2] / "tests" / "sample-exports"
COLLECTION = f"/taxii2/ledger/collections/{COLLECTION_ID}/"
OBJECTS = f"{COLLECTION}objects/"
FIRST, LAST = "x-taxii-date-added-first", "x-taxii-date-added-last"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(SAMPLE), headers={"accept": MEDIA_TYPE})


def everything(
    client: TestClient, path: str = OBJECTS, by_date: bool = False, /, **params: str
) -> list[dict[str, Any]]:
    """Page through ``path`` with ``next``, or with ``added_after`` and the date header."""
    found: list[dict[str, Any]] = []
    while True:
        response = client.get(path, params=params)
        assert response.status_code == 200, response.text
        body = response.json()
        found += body.get("objects", [])
        if not body.get("more"):
            return found
        if by_date:
            params["added_after"] = response.headers[LAST]
        else:
            params["next"] = body["next"]


def test_discovery_leads_to_the_collection(client: TestClient) -> None:
    discovery = client.get("/taxii2/")
    assert discovery.headers["content-type"] == MEDIA_TYPE
    (root,) = discovery.json()["api_roots"]
    assert discovery.json()["default"] == root
    assert MEDIA_TYPE in client.get(root).json()["versions"]
    (collection,) = client.get(f"{root}collections/").json()["collections"]
    assert collection["can_read"] and not collection["can_write"]
    by_id = client.get(f"{root}collections/{collection['id']}/").json()
    assert by_id == client.get(f"{root}collections/{collection['alias']}/").json() == collection


def test_paging_returns_every_object_once_however_it_is_done(client: TestClient) -> None:
    total = client.get("/v1/datasets").json()["files"]
    (rows,) = (f["rows"] for f in total if f["path"] == "stix_versions.parquet")
    objects = everything(client, limit="97")
    assert len(objects) == len({o["id"] for o in objects}) == rows
    assert everything(client, OBJECTS, True, limit="97") == objects
    manifest = everything(client, f"{COLLECTION}manifest/", limit="97")
    assert [m["id"] for m in manifest] == [o["id"] for o in objects]
    assert [m["date_added"] for m in manifest] == sorted(m["date_added"] for m in manifest)
    versions = {o["id"]: o["modified"] for o in objects if "modified" in o}
    assert all(m["version"] == versions[m["id"]] for m in manifest if m["id"] in versions)


def test_added_after_the_last_date_is_empty(client: TestClient) -> None:
    page = client.get(OBJECTS, params={"limit": "2"})
    dates = [page.headers[FIRST], page.headers[LAST]]
    assert dates == sorted(dates) and page.json()["more"] is True
    everything_else = client.get(f"{COLLECTION}manifest/", params={"limit": "1000"})
    while everything_else.json()["more"]:
        after = {"limit": "1000", "added_after": everything_else.headers[LAST]}
        everything_else = client.get(f"{COLLECTION}manifest/", params=after)
    empty = client.get(OBJECTS, params={"added_after": everything_else.headers[LAST]})
    assert (empty.status_code, empty.json()) == (200, {})


def test_filters(client: TestClient) -> None:
    incidents = everything(client, **{"match[type]": "incident,identity"})
    assert {o["type"] for o in incidents} == {"incident", "identity"}
    one = incidents[0]
    both = {"match[id]": one["id"], "match[type]": "vulnerability"}
    assert everything(client, **both) == []
    assert everything(client, **{"match[id]": one["id"]}) == [one]
    for version in ("last", "first", "all", "first,last", one["modified"]):
        assert everything(client, f"{OBJECTS}{one['id']}/", **{"match[version]": version}) == [one]
    old = {"match[version]": "2020-01-01T00:00:00.000Z"}
    assert everything(client, f"{OBJECTS}{one['id']}/", **old) == []
    assert everything(client, **{"match[spec_version]": "2.0"}) == []
    versions = client.get(f"{OBJECTS}{one['id']}/versions/").json()
    assert versions == {"more": False, "versions": [one["modified"]]}


@pytest.mark.parametrize(
    "query",
    [
        "limit=0",
        "limit=-1",
        "limit=x",
        "added_after=yesterday",
        "added_after=2026-13-01T00:00:00Z",
        "added_after=2026-12-01T00:00:00Z&added_after=2026-12-02T00:00:00Z",
        "next=' OR 1=1",
        "match[version]=all,last",
        "match[version]=last,last",
        "match[version]=new",
        "match[type]=",
        "match[type]=incident,,identity",
    ],
)
def test_malformed_parameters_are_refused(client: TestClient, query: str) -> None:
    response = client.get(f"{OBJECTS}?{query}")
    assert response.status_code == 400
    assert response.json()["http_status"] == "400" and response.json()["title"]
    assert response.headers["content-type"] == MEDIA_TYPE


@pytest.mark.parametrize(
    ("accept", "status"),
    [
        ("application/taxii+json;version=2.1", 200),
        ("application/taxii+json; version=2.1, application/stix+json; version=2.1", 200),
        ("application/taxii+json", 200),
        ("text/html,application/xhtml+xml,*/*;q=0.8", 200),
        ("", 200),
        ("application/taxii+json;version=2.0", 406),
        ("application/vnd.oasis.taxii+json; version=2.0", 406),
        ("text/html", 406),
    ],
)
def test_accept(client: TestClient, accept: str, status: int) -> None:
    assert client.get("/taxii2/", headers={"accept": accept}).status_code == status


def test_trailing_slashes_are_optional(client: TestClient) -> None:
    for path in ("/taxii2/", "/taxii2/ledger/", COLLECTION, OBJECTS, f"{COLLECTION}manifest/"):
        response = client.get(path.rstrip("/"), follow_redirects=False)
        assert (response.status_code, response.json()) == (200, client.get(path).json())


def test_the_feed_is_read_only(client: TestClient) -> None:
    (project,) = client.get(OBJECTS, params={"match[type]": "identity", "limit": "1"}).json()[
        "objects"
    ]
    assert client.post(OBJECTS, json={"objects": []}).status_code == 403
    assert client.delete(f"{OBJECTS}{project['id']}/").status_code == 403
    for path in (
        f"{OBJECTS}identity--unknown/",
        f"{OBJECTS}identity--unknown/versions/",
        "/taxii2/ledger/collections/unknown/objects/",
        "/taxii2/ledger/status/unknown/",
    ):
        assert client.get(path).status_code == 404


def test_an_export_without_the_feed_is_503(tmp_path: Path) -> None:
    for name in ("datasets.json", "vendors.parquet"):
        shutil.copy(SAMPLE / name, tmp_path / name)
    client = TestClient(create_app(tmp_path))
    assert client.get("/taxii2/").status_code == 200
    assert client.get(OBJECTS).status_code == 503
