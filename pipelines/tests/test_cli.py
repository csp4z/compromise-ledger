from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from ledger_pipelines.cli import main
from ledger_pipelines.config import Settings
from ledger_pipelines.corrections import COLUMNS
from ledger_pipelines.lakehouse import Lakehouse
from ledger_schemas import Incident, Organization, Provenance


def test_sources_lists_installed_crawlers(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["sources"]) == 0
    assert "cisa-kev" in capsys.readouterr().out


def test_unknown_source_exits_2(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CL_DATA_DIR", str(tmp_path))
    assert main(["crawl", "nope"]) == 2
    assert "no clearnet crawler named 'nope'" in capsys.readouterr().err


def test_corrections_reports_targets_that_match_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    corrections = tmp_path / "corrections.csv"
    corrections.write_text(
        "request_ref,target_id,action,amend_field,amend_value,reason,decided_at,public_note\n"
        "github#3,identity--00000000-0000-5000-8000-000000000000,suppress,,,inaccurate,"
        "2026-10-28T12:00:00Z,\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("CL_DATA_DIR", str(tmp_path / "lake"))
    monkeypatch.setenv("CL_CORRECTIONS_FILE", str(corrections))
    assert main(["corrections"]) == 1
    captured = capsys.readouterr()
    assert "NOT FOUND" in captured.out
    assert "1 with no matching record" in captured.err
    corrections.write_text("bad\n", encoding="utf-8")
    assert main(["corrections"]) == 2


def test_maintain_on_an_empty_lake(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CL_DATA_DIR", str(tmp_path))
    assert main(["maintain"]) == 0
    assert "expired 0 snapshot(s), deleted 0 file(s)" in capsys.readouterr().err


def test_corrections_lists_the_filings_a_removal_takes_out(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    provenance = Provenance(
        source_url="https://www.sec.gov/x",
        raw_document_id="a" * 64,
        crawled_at=datetime(2026, 10, 24, tzinfo=UTC),
        parser_id="sec-8k",
        parser_version="0.1.0",
        confidence=90,
        license="CC0-1.0",
    )
    org = Organization(sec_cik="0000000001", name="Example Corp", provenance=provenance)
    first, second = (
        Incident(
            organization_id=org.id,
            status="confirmed",
            disclosed_on=date(2026, 1, day),
            sec_accession=f"0000000001-26-{day:06d}",
            sec_form="8-K",
            sec_item="8.01",
            provenance=provenance,
        )
        for day in (5, 20)
    )
    lake = Lakehouse(settings)
    lake.append("silver.organizations", [org])
    lake.append("silver.incidents", [first, second])
    corrections = tmp_path / "corrections.csv"
    corrections.write_text(
        ",".join(COLUMNS) + f"\ngithub#1,{first.id},suppress,,,inaccurate,2026-10-28T12:00:00Z,\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("CL_DATA_DIR", str(settings.data_dir))
    monkeypatch.setenv("CL_CORRECTIONS_FILE", str(corrections))
    assert main(["corrections"]) == 0
    out = capsys.readouterr().out
    assert f"removes filing\t{first.id}" in out and f"removes filing\t{second.id}" in out
