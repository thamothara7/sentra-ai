"""Tests for SEC EDGAR Form 6-K resolution, multi-row headers, and duplicate protection."""

import json
from collections.abc import Callable
from typing import Any

import httpx
from fastapi.testclient import TestClient

from sentra_api.config import SentraSettings

_MOCK_SUBMISSIONS = {
    "cik": "0001067491",
    "name": "Infosys Limited",
    "tickers": ["INFY"],
    "filings": {
        "recent": {
            "form": ["8-K", "6-K"],
            "accessionNumber": ["0001067491-26-000010", "0001067491-26-000042"],
            "filingDate": ["2026-04-10", "2026-04-16"],
            "acceptanceDateTime": ["2026-04-10T10:00:00.000Z", "2026-04-16T11:30:00.000Z"],
            "primaryDocument": ["other.htm", "ex99_2_ifrs_inr.htm"],
            "primaryDocDescription": ["OTHER", "IFRS INR FINANCIAL STATEMENTS"],
        }
    },
}

_MOCK_EXHIBIT_HTML = """<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>Infosys Form 6-K Exhibit (Test Twin)</title></head>
<body>
  <section data-page="1">
    <h1>CONSOLIDATED STATEMENT OF COMPREHENSIVE INCOME (SYNTHETIC SEC 6-K TWIN)</h1>
    <p>Synthetic test twin mirroring SEC Form 6-K Exhibit structure for Infosys Limited (INR crore).</p>
    <table data-table="1" data-unit="₹ crore">
      <caption>Consolidated Statement of Comprehensive Income (in ₹ crore)</caption>
      <thead>
        <tr>
          <th rowspan="2">Particulars (in ₹ crore)</th>
          <th colspan="2">Year ended March 31,</th>
        </tr>
        <tr>
          <th>2025</th>
          <th>2026</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td>Revenues</td>
          <td>1,62,990</td>
          <td>1,78,650</td>
        </tr>
        <tr>
          <td>Gross profit</td>
          <td>49,100</td>
          <td>53,915</td>
        </tr>
      </tbody>
    </table>
  </section>
</body>
</html>
"""


def test_sec_6k_import_twice_with_multi_row_headers_and_restricted_excerpts(
    settings: SentraSettings,
    client_factory: Callable[[Any, SentraSettings | None], TestClient],
) -> None:
    def sec_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("User-Agent") == "SentraResearch test@example.org"
        url = str(request.url)
        if url.endswith("CIK0001067491.json"):
            return httpx.Response(200, json=_MOCK_SUBMISSIONS)
        if url.endswith("ex99_2_ifrs_inr.htm"):
            return httpx.Response(
                200,
                content=_MOCK_EXHIBIT_HTML.encode("utf-8"),
                headers={"content-type": "text/html; charset=utf-8"},
            )
        return httpx.Response(404)

    sec_settings = settings.model_copy(
        update={"sec_user_agent": "SentraResearch test@example.org"}
    )
    client = client_factory(sec_handler, sec_settings)

    first = client.post("/api/imports/sec-6k", json={"cik": "0001067491"})
    assert first.status_code == 201
    first_body = first.json()
    assert first_body["status"] == "imported"
    assert first_body["facts_count"] == 4
    doc = first_body["document_version"]
    assert doc["company_id"] == "infosys-limited"
    assert doc["published_at"] == "2026-04-16T11:30:00Z"
    assert doc["permissions"]["public_export"] == "denied"
    assert doc["permissions"]["excerpt_display"] == "restricted"

    # Re-importing the exact same filing deduplicates cleanly
    second = client.post("/api/imports/sec-6k", json={"cik": "0001067491"})
    assert second.status_code == 200
    assert second.json()["status"] == "duplicate"
    assert second.json()["document_version"]["document_version_id"] == doc["document_version_id"]

    # Replay mode on 2026-05-01 excludes it because observed_at is current ingestion time
    replay_may = client.get(
        "/api/evidence",
        params={
            "company_id": "infosys-limited",
            "metric_key": "revenue",
            "as_of": "2026-05-01",
            "cutoff_mode": "replay",
        },
    ).json()
    assert replay_may["items"] == []
    assert replay_may["excluded_cutoff_count"] == 1

    # Public-information mode on 2026-05-01 includes it because SEC acceptance was 2026-04-16
    ev = client.get(
        "/api/evidence",
        params={
            "company_id": "infosys-limited",
            "metric_key": "revenue",
            "as_of": "2026-05-01",
            "cutoff_mode": "public",
        },
    ).json()
    assert len(ev["items"]) == 2
    values = [item["fact"]["value_decimal"] for item in ev["items"]]
    assert values == ["162990", "178650"]
    assert all(item["fact"]["excerpt_restricted"] is True for item in ev["items"])
    assert ev["items"][0]["fact"]["locator"]["column"] == "Year ended March 31, 2025"
    assert ev["items"][1]["fact"]["locator"]["column"] == "Year ended March 31, 2026"
    assert json.loads(json.dumps(ev))["company_id"] == "infosys-limited"
