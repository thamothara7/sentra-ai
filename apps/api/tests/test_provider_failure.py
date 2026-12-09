"""Tests for restricted provider boundaries and explicit provider failures."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from fastapi.testclient import TestClient
from sentra_api.config import SentraSettings


def _load_manifest(fixtures_dir: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((fixtures_dir / "manifest.json").read_text(encoding="utf-8"))
    return data


def test_provider_failure_on_sec_without_user_agent_and_http_503(
    settings: SentraSettings,
    fixtures_dir: Path,
    client_factory: Callable[[Any, SentraSettings | None], TestClient],
) -> None:
    manifest = _load_manifest(fixtures_dir)
    manifest["is_synthetic"] = False

    def fail_503(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Service Unavailable")

    client = client_factory(fail_503, None)

    # 1. SEC EDGAR fetch without SENTRA_SEC_USER_AGENT fails explicitly with 503
    sec_missing_ua = client.post(
        "/api/imports/fetch",
        json={
            "manifest": manifest,
            "provider_id": "sec-edgar",
            "url": "https://data.sec.gov/Archives/edgar/data/1067491/test.html",
        },
    )
    assert sec_missing_ua.status_code == 503
    assert sec_missing_ua.json()["error_code"] == "user_agent_required"

    # 2. Unlisted host is blocked by allowlist
    blocked_host = client.post(
        "/api/imports/fetch",
        json={
            "manifest": manifest,
            "provider_id": "unlisted",
            "url": "https://untrusted.example.com/filing.html",
        },
    )
    assert blocked_host.status_code == 403
    assert blocked_host.json()["error_code"] == "host_not_allowlisted"

    # 3. Private IP / SSRF attempt is blocked
    ssrf = client.post(
        "/api/imports/fetch",
        json={
            "manifest": manifest,
            "provider_id": "local",
            "url": "https://127.0.0.1/secret.json",
        },
    )
    assert ssrf.status_code == 403
    assert ssrf.json()["error_code"] == "blocked_private_host"

    # 4. Upstream 503 on allowlisted provider surfaces explicit provider failure in source status
    rbi_fail = client.post(
        "/api/imports/fetch",
        json={
            "manifest": manifest,
            "provider_id": "rbi-publications",
            "url": "https://www.rbi.org.in/test/report.html",
        },
    )
    assert rbi_fail.status_code == 503
    assert rbi_fail.json()["error_code"] == "http_503"

    sources = client.get("/api/sources/status").json()
    assert sources["overall_status"] == "degraded"
    by_id = {p["provider_id"]: p for p in sources["providers"]}
    assert by_id["rbi-publications"]["status"] == "unavailable"
    assert by_id["rbi-publications"]["last_error_code"] == "http_503"


def test_provider_timeout_and_successful_remote_fetch(
    settings: SentraSettings,
    fixtures_dir: Path,
    client_factory: Callable[[Any, SentraSettings | None], TestClient],
) -> None:
    manifest = _load_manifest(fixtures_dir)
    html = (fixtures_dir / "filing.html").read_text(encoding="utf-8")

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out", request=request)

    timeout_client = client_factory(timeout_handler, None)
    timeout_resp = timeout_client.post(
        "/api/imports/fetch",
        json={
            "manifest": manifest,
            "provider_id": "rbi-publications",
            "url": "https://www.rbi.org.in/test/report.html",
        },
    )
    assert timeout_resp.status_code == 504
    assert timeout_resp.json()["error_code"] == "provider_timeout"

    def ok_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=html.encode("utf-8"),
            headers={"content-type": "text/html; charset=utf-8"},
        )

    sec_settings = settings.model_copy(update={"sec_user_agent": "SentraTest contact@sentra.local"})
    ok_client = client_factory(ok_handler, sec_settings)
    ok_resp = ok_client.post(
        "/api/imports/fetch",
        json={
            "manifest": manifest,
            "provider_id": "sec-edgar",
            "url": "https://www.sec.gov/Archives/edgar/data/1067491/filing.html",
        },
    )
    assert ok_resp.status_code == 201
    assert ok_resp.json()["facts_count"] == 2
