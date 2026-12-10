"""Tests for Atlas import, deduplication, malformed input, unknown pub time, and evidence."""

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from sentra_api.config import SentraSettings


def _load_synthetic_payload(fixtures_dir: Path) -> tuple[dict[str, Any], str]:
    manifest: dict[str, Any] = json.loads((fixtures_dir / "manifest.json").read_text(encoding="utf-8"))
    html = (fixtures_dir / "filing.html").read_text(encoding="utf-8")
    return manifest, html


def test_import_twice_creates_one_version_with_two_hand_checked_facts(
    client: TestClient,
    fixtures_dir: Path,
) -> None:
    manifest, html = _load_synthetic_payload(fixtures_dir)

    first = client.post(
        "/api/imports",
        json={
            "manifest": manifest,
            "media_type": "text/html",
            "content_utf8": html,
            "idempotency_key": "sync-twin-run-1",
        },
    )
    assert first.status_code == 201
    first_body = first.json()
    assert first_body["status"] == "imported"
    assert first_body["created"] is True
    assert first_body["facts_count"] == 2
    assert first_body["hand_checked_facts_count"] == 2

    doc_v1 = first_body["document_version"]
    assert doc_v1["version_label"] == "v1"
    assert doc_v1["is_synthetic"] is True
    assert doc_v1["reporting_scope"] == "Consolidated"
    assert len(doc_v1["content_sha256"]) == 64

    # Re-import exact same document with a fresh request / no idempotency key
    second = client.post(
        "/api/imports",
        json={
            "manifest": manifest,
            "media_type": "text/html",
            "content_utf8": html,
        },
    )
    assert second.status_code == 200
    second_body = second.json()
    assert second_body["status"] == "duplicate"
    assert second_body["created"] is False
    assert second_body["document_version"]["document_version_id"] == doc_v1["document_version_id"]
    assert second_body["facts_count"] == 2

    # Company endpoint shows exactly 1 document version and 2 facts
    companies = client.get("/api/companies").json()["companies"]
    assert len(companies) == 1
    assert companies[0]["company_id"] == "company-a-synthetic"
    assert companies[0]["document_versions_count"] == 1
    assert companies[0]["facts_count"] == 2

    company_detail = client.get("/api/companies/company-a-synthetic").json()
    assert len(company_detail["documents"]) == 1

    # Evidence query before observed_at excludes it; on 2026-05-21 returns both facts
    before_obs = client.get(
        "/api/evidence",
        params={"company_id": "company-a-synthetic", "as_of": "2026-05-20"},
    ).json()
    assert before_obs["items"] == []
    assert before_obs["excluded_cutoff_count"] == 1

    on_cutoff = client.get(
        "/api/evidence",
        params={"company_id": "company-a-synthetic", "as_of": "2026-05-21"},
    ).json()
    assert len(on_cutoff["items"]) == 2
    facts = [item["fact"] for item in on_cutoff["items"]]
    assert [f["period_label"] for f in facts] == ["FY25", "FY26"]
    assert [f["value_decimal"] for f in facts] == ["1000", "1200"]
    assert all(f["display_unit"] == "₹ crore" for f in facts)
    assert all(f["is_hand_checked"] is True for f in facts)
    assert facts[0]["locator"]["page"] == 14
    assert facts[0]["locator"]["table"] == 2
    assert facts[0]["locator"]["row"] == "Revenue"
    assert facts[0]["locator"]["column"] == "FY25"
    assert on_cutoff["items"][0]["data_mode"] == "DEMO DATA"

    # Single fact detail endpoint resolves exact provenance and page passages
    fact_detail = client.get(f"/api/evidence/{facts[1]['fact_id']}").json()
    assert fact_detail["fact"]["value_decimal"] == "1200"
    assert fact_detail["document"]["content_sha256"] == doc_v1["content_sha256"]
    assert len(fact_detail["passages"]) >= 1

    # Idempotency conflict check when reusing same key with altered payload
    conflict = client.post(
        "/api/imports",
        json={
            "manifest": manifest,
            "media_type": "text/html",
            "content_utf8": html.replace("excerpt", "altered excerpt"),
            "idempotency_key": "sync-twin-run-1",
        },
    )
    assert conflict.status_code == 409

    # Confirm invalid as_of cutoff is rejected cleanly with 422
    bad_cutoff = client.get("/api/evidence", params={"as_of": "2026-05-21T09:00:00"})
    assert bad_cutoff.status_code == 422


def test_multipart_pdf_and_restricted_excerpt_display(
    client: TestClient,
    fixtures_dir: Path,
) -> None:
    manifest, html = _load_synthetic_payload(fixtures_dir)
    manifest["document_id"] = "restricted-demo"
    manifest["permissions"]["excerpt_display"] = "restricted"

    resp = client.post(
        "/api/imports/multipart",
        data={"manifest_json": json.dumps(manifest)},
        files={"file": ("filing.html", html.encode("utf-8"), "text/html")},
    )
    assert resp.status_code == 201
    doc_id = resp.json()["document_version"]["document_version_id"]
    doc_resp = client.get(f"/api/documents/{doc_id}").json()
    assert doc_resp["facts"][0]["excerpt_restricted"] is True
    assert "restricted" in doc_resp["facts"][0]["locator"]["excerpt"].lower()
    assert doc_resp["passages"][0]["excerpt_restricted"] is True


def test_unknown_publication_time_is_explicit_and_excluded_from_cutoff(
    client: TestClient,
    fixtures_dir: Path,
) -> None:
    manifest = json.loads((fixtures_dir / "manifest_unknown_pub.json").read_text(encoding="utf-8"))
    html = (fixtures_dir / "filing.html").read_text(encoding="utf-8")

    resp = client.post(
        "/api/imports",
        json={
            "manifest": manifest,
            "media_type": "text/html",
            "content_utf8": html,
        },
    )
    assert resp.status_code == 201
    doc = resp.json()["document_version"]
    assert doc["published_at"] is None
    assert doc["publication_time_status"] == "unknown"

    # Point-in-time cutoff MUST exclude unknown publication time by default
    cutoff_resp = client.get(
        "/api/evidence",
        params={"company_id": "company-a-synthetic", "as_of": "2026-12-01"},
    ).json()
    assert cutoff_resp["items"] == []
    assert cutoff_resp["excluded_unknown_publication_count"] == 1

    # Explicit opt-in allows inspecting the undated record
    inspect_resp = client.get(
        "/api/evidence",
        params={
            "company_id": "company-a-synthetic",
            "include_unknown_publication_time": "true",
        },
    ).json()
    assert len(inspect_resp["items"]) == 2
    assert inspect_resp["items"][0]["document"]["publication_time_status"] == "unknown"

    # Source status counts surface unknown publication time count
    status_resp = client.get("/api/sources/status").json()
    assert status_resp["unknown_publication_time_count"] == 1


def test_malformed_inputs_and_unauthorized_permissions_rejected(
    client: TestClient,
    settings: SentraSettings,
    fixtures_dir: Path,
) -> None:
    manifest, html = _load_synthetic_payload(fixtures_dir)

    # 1. Empty document bytes
    empty_resp = client.post(
        "/api/imports",
        json={"manifest": manifest, "media_type": "text/html", "content_utf8": ""},
    )
    assert empty_resp.status_code == 422

    # 2. Corrupt HTML / unparseable numeric cell
    bad_html = html.replace("1,200", "NOT_A_NUMBER")
    bad_cell = client.post(
        "/api/imports",
        json={"manifest": manifest, "media_type": "text/html", "content_utf8": bad_html},
    )
    assert bad_cell.status_code == 422

    # 3. Hand-checked mismatch
    mismatched_html = html.replace("1,200", "1,300")
    mismatch = client.post(
        "/api/imports",
        json={"manifest": manifest, "media_type": "text/html", "content_utf8": mismatched_html},
    )
    assert mismatch.status_code == 422

    # 4. Corrupt PDF header
    bad_pdf = client.post(
        "/api/imports",
        json={"manifest": manifest, "media_type": "application/pdf", "content_utf8": "not-a-pdf"},
    )
    assert bad_pdf.status_code == 422

    # 5. Naive timestamp without timezone rejected by manifest Pydantic validation
    naive_manifest = dict(manifest)
    naive_manifest["published_at"] = "2026-05-20T16:00:00"
    naive_resp = client.post(
        "/api/imports",
        json={"manifest": naive_manifest, "media_type": "text/html", "content_utf8": html},
    )
    assert naive_resp.status_code == 422

    # 6. SHA-256 mismatch
    sha_manifest = dict(manifest)
    sha_manifest["expected_sha256"] = "0" * 64
    sha_resp = client.post(
        "/api/imports",
        json={"manifest": sha_manifest, "media_type": "text/html", "content_utf8": html},
    )
    assert sha_resp.status_code == 422

    # 7. Missing retention permission rejected with 403
    denied_manifest = json.loads(json.dumps(manifest))
    denied_manifest["permissions"]["retention"] = "unknown"
    denied_resp = client.post(
        "/api/imports",
        json={"manifest": denied_manifest, "media_type": "text/html", "content_utf8": html},
    )
    assert denied_resp.status_code == 403

    # 8. Oversized upload rejected cleanly
    big_html = html + (" " * (settings.max_import_bytes + 10))
    big_resp = client.post(
        "/api/imports",
        json={"manifest": manifest, "media_type": "text/html", "content_utf8": big_html},
    )
    assert big_resp.status_code == 422

    # Confirm none of the malformed imports corrupted DB state
    assert client.get("/api/companies").json()["companies"] == []
    assert client.get("/health").json()["documents_count"] == 0
