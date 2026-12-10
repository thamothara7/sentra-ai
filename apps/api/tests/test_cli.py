"""CLI entrypoint tests confirming reproducible two-import deduplication."""

import json
from pathlib import Path

from pytest import CaptureFixture

from sentra_api.cli import main


def test_cli_import_twice_and_query_evidence(
    tmp_path: Path,
    capsys: CaptureFixture[str],
    fixtures_dir: Path,
) -> None:
    data_dir = tmp_path / "cli_data"
    manifest_path = fixtures_dir / "manifest.json"
    filing_path = fixtures_dir / "filing.html"

    code1 = main(
        [
            "--data-dir",
            str(data_dir),
            "import-doc",
            "--manifest",
            str(manifest_path),
            "--file",
            str(filing_path),
        ]
    )
    assert code1 == 0
    out1 = json.loads(capsys.readouterr().out)
    assert out1["status"] == "imported"
    assert out1["facts_count"] == 2
    assert out1["hand_checked_facts_count"] == 2

    code2 = main(
        [
            "--data-dir",
            str(data_dir),
            "import-doc",
            "--manifest",
            str(manifest_path),
            "--file",
            str(filing_path),
        ]
    )
    assert code2 == 0
    out2 = json.loads(capsys.readouterr().out)
    assert out2["status"] == "duplicate"
    assert (
        out2["document_version"]["document_version_id"]
        == out1["document_version"]["document_version_id"]
    )

    code3 = main(
        [
            "--data-dir",
            str(data_dir),
            "evidence",
            "--company-id",
            "company-a-synthetic",
            "--as-of",
            "2026-05-21",
        ]
    )
    assert code3 == 0
    ev = json.loads(capsys.readouterr().out)
    assert len(ev["items"]) == 2
