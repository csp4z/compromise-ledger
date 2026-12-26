import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from ledger_api.app import MAX_LIMIT, create_app

SAMPLE = Path(__file__).parents[2] / "tests" / "sample-exports"


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(SAMPLE))


def test_health_and_manifest(client: TestClient) -> None:
    health = client.get("/health")
    assert health.status_code == 200 and health.json()["status"] == "ok"
    manifest = client.get("/v1/datasets").json()
    assert {s["id"] for s in manifest["sources"]} >= {"cisa-kev", "nvd"}
    assert health.headers["cache-control"] == "public, max-age=300"


def test_no_export_yet_is_503(tmp_path: Path) -> None:
    empty = TestClient(create_app(tmp_path))
    assert empty.get("/health").status_code == 503
    assert empty.get("/v1/kev").status_code == 503


def test_summary_and_monthly(client: TestClient) -> None:
    groups = {g["vendor_group"]: g for g in client.get("/v1/summary").json()}
    assert set(groups) == {"security_vendors", "all_other_vendors"}
    assert 0 <= groups["security_vendors"]["ransomware_share"] <= 1
    months = client.get("/v1/stats/monthly").json()
    assert months == sorted(months, key=lambda m: m["month"])


def test_incidents(client: TestClient) -> None:
    everything = client.get("/v1/incidents", params={"limit": 1000}).json()
    assert everything["total"] > 0
    dates = [i["first_disclosed_on"] for i in everything["items"]]
    assert dates == sorted(dates, reverse=True)
    material = client.get("/v1/incidents", params={"material": "true"}).json()
    assert 0 < material["total"] <= everything["total"]
    assert all(i["material"] and i["status"] == "confirmed" for i in material["items"])


def test_an_older_export_serves_what_it_has(client: TestClient, tmp_path: Path) -> None:
    for path in SAMPLE.iterdir():
        if not path.name.startswith(("vendor_signals", "breach_notice")):
            (tmp_path / path.name).write_bytes(path.read_bytes())
    older = TestClient(create_app(tmp_path))
    assert older.get("/v1/summary").status_code == 200
    assert older.get("/v1/stats/vendor-signals").status_code == 503
    assert older.get("/v1/stats/breach-notices/yearly").status_code == 503


def test_signals(client: TestClient) -> None:
    groups = {g["vendor_group"]: g for g in client.get("/v1/stats/signals").json()}
    security = groups["security_vendors"]
    assert 0 < security["automatable_total"] <= security["ssvc_assessed"] <= security["kev_count"]
    assert security["epss_scored"] + security["epss_unscored"] == security["epss_asked"]
    assert security["cna_scored_lower"] <= security["cvss_both_scored"]
    vendors = client.get("/v1/stats/vendor-signals", params={"security_vendor": "true"}).json()
    assert vendors and all(v["is_security_vendor"] for v in vendors)
    counts = [v["kev_count"] for v in vendors]
    assert counts == sorted(counts, reverse=True)
    fortinet = next(v for v in vendors if v["slug"] == "fortinet")
    assert fortinet["automatable_total"] <= fortinet["automatable"] <= fortinet["ssvc_assessed"]


def test_breach_notice_statistics(client: TestClient) -> None:
    years = client.get("/v1/stats/breach-notices/yearly").json()
    assert [y["year"] for y in years] == sorted(y["year"] for y in years)
    assert all(y["ransomware"] <= y["cyberattacks"] <= y["notices"] for y in years)
    groups = client.get("/v1/stats/breach-notices/groups", params={"dimension": "industry"}).json()
    assert groups and {g["dimension"] for g in groups} == {"industry"}
    assert sum(g["notices"] for g in groups) == sum(y["notices"] for y in years)
    assert client.get("/v1/stats/breach-notices/groups?dimension=name").status_code == 422
    # Aggregates only: nothing in these responses names a notifying organization.
    assert not any("name" in key for row in [*years, *groups] for key in row)


def test_vulnerability_carries_the_new_signals(client: TestClient) -> None:
    body = client.get("/v1/vulnerabilities/CVE-2024-0012").json()
    assert body["cve_assigner"] == "palo_alto"
    assert (body["ssvc_automatable"], body["ssvc_technical_impact"]) == ("yes", "total")
    # Published on the day CISA listed it, so EPSS had no score the day before.
    assert body["epss_before_kev"] is None
    assert {"cve-list", "cisa-kev", "nvd"} <= set(body["sources"].split(";"))


def test_cve_share(client: TestClient) -> None:
    rows = {r["slug"]: r for r in client.get("/v1/stats/cve-share").json()}
    fortinet = rows["fortinet"]
    assert 0 < fortinet["nvd_kev_count"] <= fortinet["nvd_cve_count"]
    assert fortinet["kev_share"] == round(fortinet["nvd_kev_count"] / fortinet["nvd_cve_count"], 4)


def test_kev_filters_and_paging(client: TestClient) -> None:
    everything = client.get("/v1/kev", params={"limit": MAX_LIMIT}).json()
    assert everything["total"] == len(everything["items"]) == 40
    page = client.get("/v1/kev", params={"limit": 5, "offset": 5}).json()
    assert page["items"] == everything["items"][5:10] and page["total"] == 40

    pan = client.get("/v1/kev", params={"vendor": "palo-alto-networks"}).json()
    assert pan["total"] > 0 and {i["vendor_slug"] for i in pan["items"]} == {"palo-alto-networks"}
    security = client.get("/v1/kev", params={"security_vendor": "true", "limit": MAX_LIMIT}).json()
    assert all(i["is_security_vendor"] for i in security["items"])
    known = client.get("/v1/kev", params={"ransomware": "known", "limit": MAX_LIMIT}).json()
    assert all(i["kev_ransomware_use"] == "known" for i in known["items"])
    recent = client.get("/v1/kev", params={"added_since": "2026-01-01", "limit": MAX_LIMIT}).json()
    assert all(i["kev_date_added"] >= "2026-01-01" for i in recent["items"])


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": MAX_LIMIT + 1},
        {"vendor": "Bad Slug"},
        {"ransomware": "maybe"},
        {"added_since": "yesterday"},
    ],
)
def test_rejects_bad_parameters(client: TestClient, params: dict[str, object]) -> None:
    assert client.get("/v1/kev", params=params).status_code == 422


def test_vulnerability_detail(client: TestClient) -> None:
    cve = client.get("/v1/kev", params={"vendor": "fortinet", "limit": 1}).json()["items"][0]
    detail = client.get(f"/v1/vulnerabilities/{cve['cve_id']}").json()
    assert detail["cve_id"] == cve["cve_id"] and detail["in_kev"] is True
    assert "nvd" in detail["sources"] and detail["products"]
    assert client.get("/v1/vulnerabilities/CVE-1999-0001").status_code == 404
    assert client.get("/v1/vulnerabilities/not-a-cve").status_code == 422


def test_vendors(client: TestClient) -> None:
    security = client.get("/v1/vendors", params={"security_vendor": "true"}).json()
    assert security["total"] > 0 and all(v["is_security_vendor"] for v in security["items"])
    counts = [v["kev_count"] for v in security["items"]]
    assert counts == sorted(counts, reverse=True)
    fortinet = client.get("/v1/vendors/fortinet").json()
    assert fortinet["name"] == "Fortinet" and fortinet["kev"]
    assert client.get("/v1/vendors/no-such-vendor").status_code == 404
    assert client.get("/v1/vendors/Not_A_Slug").status_code == 422


def test_unresolved_names(client: TestClient) -> None:
    names = {n["vendor_name"] for n in client.get("/v1/unresolved-vendor-names").json()}
    assert "Npm package" in names


def test_injection_attempts_are_inert(client: TestClient) -> None:
    attempt = "'; DROP VIEW vendors; --"
    assert client.get("/v1/kev", params={"vendor": attempt}).status_code == 422
    assert client.get("/v1/vendors").status_code == 200


def test_openapi_is_published(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    assert {"/v1/kev", "/v1/vendors/{slug}", "/v1/summary"} <= set(spec["paths"])
    assert "not endorsed or certified by the NVD" in spec["info"]["description"]


def test_sample_export_matches_its_manifest() -> None:
    # Guards against tools rewriting the committed files (line endings, whitespace).
    manifest = json.loads((SAMPLE / "datasets.json").read_text())
    for entry in manifest["files"]:
        digest = hashlib.sha256((SAMPLE / entry["path"]).read_bytes()).hexdigest()
        assert digest == entry["sha256"], f"{entry['path']} changed; run `make sample-exports`"


def test_records_say_whether_they_are_disputed(client: TestClient) -> None:
    for path in ("/v1/incidents", "/v1/kev"):
        item = client.get(path, params={"limit": 1}).json()["items"][0]
        assert (item["disputed"], item["dispute_note"]) == (False, None)
    cve = client.get("/v1/kev", params={"limit": 1}).json()["items"][0]["cve_id"]
    assert client.get(f"/v1/vulnerabilities/{cve}").json()["disputed"] is False
