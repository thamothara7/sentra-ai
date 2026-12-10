"""API instance access-token boundary tests."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from sentra_api.api.app import create_app
from sentra_api.config import SentraSettings


def test_configured_token_protects_api_and_leaves_health_probe_open(
    tmp_path: Path,
) -> None:
    token = "sentra-test-token-that-is-long-enough-123456"
    settings = SentraSettings(
        data_dir=tmp_path / "data",
        api_access_token=SecretStr(token),
    )

    with TestClient(create_app(settings=settings)) as client:
        missing = client.get("/api/companies")
        write_missing = client.post("/api/prices/import", json={})
        invalid = client.get("/api/companies", headers={"Authorization": "Bearer wrong"})
        valid = client.get("/api/companies", headers={"Authorization": f"Bearer {token}"})
        api_health = client.get("/api/health")
        public_health = client.get("/health")

    assert missing.status_code == 401
    assert missing.json()["error_code"] == "authentication_required"
    assert missing.headers["www-authenticate"] == "Bearer"
    assert token not in missing.text
    assert write_missing.status_code == 401
    assert invalid.status_code == 401
    assert valid.status_code == 200
    assert api_health.status_code == 401
    assert public_health.status_code == 200


def test_token_gate_allows_cors_preflight_and_cors_error_response(tmp_path: Path) -> None:
    settings = SentraSettings(
        data_dir=tmp_path / "data",
        api_access_token=SecretStr("sentra-test-token-that-is-long-enough-123456"),
        cors_origins="https://workspace.example",
    )

    with TestClient(create_app(settings=settings)) as client:
        preflight = client.options(
            "/api/companies",
            headers={
                "Origin": "https://workspace.example",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )
        unauthorized = client.get(
            "/api/companies", headers={"Origin": "https://workspace.example"}
        )

    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "https://workspace.example"
    assert unauthorized.status_code == 401
    assert unauthorized.headers["access-control-allow-origin"] == "https://workspace.example"


def test_access_token_must_be_long_and_non_whitespace() -> None:
    with pytest.raises(ValidationError, match="at least 32"):
        SentraSettings(api_access_token=SecretStr("too-short"))

    with pytest.raises(ValidationError, match="non-whitespace"):
        SentraSettings(api_access_token=SecretStr("x" * 16 + " " + "y" * 16))

    assert SentraSettings(api_access_token=SecretStr("")).api_access_token is None
