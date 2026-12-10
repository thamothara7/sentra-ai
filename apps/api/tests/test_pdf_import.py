"""PDF extraction test verifying page- and table-aware parsing with locators."""

import json
from pathlib import Path

from fastapi.testclient import TestClient

from sentra_api.atlas.parsers import _repair_pdf_split_rows


def _build_minimal_table_pdf() -> bytes:
    """Build a valid single-page PDF with drawn table lines and two revenue facts."""
    stream_ops = "\n".join(
        [
            "0.5 w",
            # Horizontal rules
            "50 720 m 420 720 l S",
            "50 698 m 420 698 l S",
            "50 676 m 420 676 l S",
            # Vertical rules
            "50 676 m 50 720 l S",
            "220 676 m 220 720 l S",
            "320 676 m 320 720 l S",
            "420 676 m 420 720 l S",
            # Header row
            "BT /F1 10 Tf 56 705 Td (Particulars \\(INR crore\\)) Tj ET",
            "BT /F1 10 Tf 230 705 Td (FY25) Tj ET",
            "BT /F1 10 Tf 330 705 Td (FY26) Tj ET",
            # Data row
            "BT /F1 10 Tf 56 683 Td (Revenue) Tj ET",
            "BT /F1 10 Tf 230 683 Td (1,000) Tj ET",
            "BT /F1 10 Tf 330 683 Td (1,200) Tj ET",
        ]
    ).encode("latin-1")

    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_ops)} >>\nstream\n".encode("latin-1")
            + stream_ops
            + b"\nendstream\nendobj\n"
        ),
    ]

    buf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)

    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    buf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    buf.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(buf)


def test_pdf_split_cell_repair_requires_same_text_line() -> None:
    rows = [
        ["", "Note", "Year ended March 31, 2026", "Year ended March 31, 2025"],
        ["Revenue from operations", "12", "", "2,55,324"],
        ["", "", "2,67,021", ""],
        ["Profit for the year", "", "49,454", "48,797"],
        ["", "", "49,454", "48,797"],
    ]
    same_line = (
        "Revenue from operations 12 2,67,021 2,55,324\n"
        "Profit for the year 49,454 48,797"
    )
    repaired = _repair_pdf_split_rows(rows, same_line)
    assert repaired[1] == ["Revenue from operations", "12", "2,67,021", "2,55,324"]
    assert repaired[-1] == ["", "", "49,454", "48,797"]
    assert len(repaired) == 4

    separate_lines = "Revenue from operations 12 2,55,324\n2,67,021"
    assert _repair_pdf_split_rows(rows, separate_lines) == rows


def test_pdf_multipart_import_preserves_page_table_locators(
    client: TestClient,
    fixtures_dir: Path,
) -> None:
    manifest = json.loads((fixtures_dir / "manifest.json").read_text(encoding="utf-8"))
    manifest["document_id"] = "demo-a-pdf"
    manifest["hand_checked_expectations"] = [
        {
            "metric_key": "revenue",
            "period_label": "FY25",
            "expected_value_decimal": "1000",
            "expected_page": 1,
            "expected_table": 1,
            "expected_row_contains": "Revenue",
            "expected_column_contains": "FY25",
        },
        {
            "metric_key": "revenue",
            "period_label": "FY26",
            "expected_value_decimal": "1200",
            "expected_page": 1,
            "expected_table": 1,
            "expected_row_contains": "Revenue",
            "expected_column_contains": "FY26",
        },
    ]

    pdf_bytes = _build_minimal_table_pdf()
    resp = client.post(
        "/api/imports/multipart",
        data={"manifest_json": json.dumps(manifest)},
        files={"file": ("results.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["facts_count"] == 2
    assert body["hand_checked_facts_count"] == 2
    assert body["document_version"]["media_type"] == "application/pdf"
    assert body["facts"][0]["locator"]["page"] == 1
    assert body["facts"][0]["locator"]["table"] == 1
