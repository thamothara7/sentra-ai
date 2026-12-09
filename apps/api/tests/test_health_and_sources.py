"""Integration tests for health and source status endpoints."""

from fastapi.testclient import TestClient


def test_health_endpoints(client: TestClient) -> None:
    for path in ("/health", "/api/health"):
        resp = client.get(path)
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "ok"
        assert body["database_status"] == "connected"
        assert body["sqlite_version"]
        assert body["documents_count"] == 0
        assert body["facts_count"] == 0


def test_sources_status_exposes_unconfigured_providers(client: TestClient) -> None:
    resp = client.get("/api/sources/status")
    assert resp.status_code == 200
    body = resp.json()
    assert body["documents_total"] == 0
    assert body["unknown_publication_time_count"] == 0
    providers = {p["provider_id"]: p for p in body["providers"]}
    assert providers["synthetic-fixture"]["status"] == "healthy"
    assert providers["local-manifest"]["status"] == "healthy"
    assert providers["sec-edgar"]["status"] == "unconfigured"
    assert providers["model-provider"]["status"] == "unconfigured"
