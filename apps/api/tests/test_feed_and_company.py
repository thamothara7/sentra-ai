"""Tests for unified Intelligence Feed, Quarantine filtering, and ratio unit typing."""

import json
from pathlib import Path

from fastapi.testclient import TestClient


def test_intelligence_feed_quarantine_filter_and_ratio_units(
    client: TestClient, fixtures_dir: Path
) -> None:
    manifest = json.loads((fixtures_dir / "manifest.json").read_text())
    html = (fixtures_dir / "filing.html").read_text().replace(
        "</tbody>",
        "<tr><td>Debt equity ratio</td><td>1.4</td><td>1.2</td></tr></tbody>",
    )
    imp = client.post(
        "/api/imports",
        json={"manifest": manifest, "media_type": "text/html", "content_utf8": html},
    )
    assert imp.status_code == 201
    ratio_facts = [
        f for f in imp.json()["facts"] if f["metric_key"] == "debt_equity_ratio"
    ]
    assert len(ratio_facts) == 2
    assert all(f["unit_scale"] == "times" and f["currency"] == "NONE" for f in ratio_facts)

    run = client.post(
        "/api/research/runs",
        json={
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-21",
            "provider_mode": "fixture_only",
        },
    )
    assert run.status_code == 201
    report_id = run.json()["report"]["report_id"]

    # Submit an unverified rumour through ShockLab so quarantine appears in feed
    shock = client.post(
        f"/api/vault/reports/{report_id}/events",
        json={
            "parent_version": 1,
            "as_of": "2026-06-06",
            "idempotency_key": "feed-rumour",
            "unverified_note": "Rumour about unannounced margin restatement.",
        },
    )
    assert shock.status_code == 200
    assert shock.json()["outcome"] == "quarantined"

    full_feed = client.get("/api/feed?company_id=company-a-synthetic").json()
    kinds = {item["kind"] for item in full_feed["items"]}
    assert {"import", "shield", "run", "shock"}.issubset(kinds)

    q_feed = client.get("/api/feed?quarantined_only=true").json()
    assert q_feed["quarantined_count"] >= 2
    assert all(
        item["disposition"] in {"quarantined", "rejected", "rejected_malformed", "rejected_unauthorized", "rejected_candidate", "failed", "insufficient_evidence"}
        for item in q_feed["items"]
    )
