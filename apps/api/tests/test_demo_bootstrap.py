"""Tests for auto-seed demo startup and CORS settings."""

from pathlib import Path

from fastapi.testclient import TestClient

from sentra_api.api.app import create_app
from sentra_api.config import SentraSettings


def test_auto_seed_demo_lifespan_is_idempotent(tmp_path: Path) -> None:
    settings = SentraSettings(
        data_dir=tmp_path,
        auto_seed_demo=True,
        auto_seed_prices=True,
        cors_origins="https://sentra-ai-khaki.vercel.app",
    )
    with TestClient(create_app(settings)) as first_boot:
        health = first_boot.get("/health").json()
        assert health["documents_count"] == 2
        assert health["facts_count"] == 4
        runs = first_boot.get("/api/research/runs").json()["runs"]
        assert len(runs) == 1
        assert runs[0]["status"] == "published"
        prices = first_boot.get(
            "/api/prices?company_id=company-a-synthetic&as_of=2026-05-21"
        ).json()
        assert len(prices) == 68
        assert all(p["is_synthetic"] is True for p in prices)
        fc = first_boot.post(
            "/api/forecast/evaluate",
            json={
                "company_id": "company-a-synthetic",
                "as_of": "2026-05-21",
                "cutoff_mode": "replay",
            },
        )
        assert fc.status_code == 200
        assert fc.json()["status"] == "completed"

        cors_preflight = first_boot.options(
            "/api/companies",
            headers={
                "Origin": "https://sentra-ai-khaki.vercel.app",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert (
            cors_preflight.headers.get("access-control-allow-origin")
            == "https://sentra-ai-khaki.vercel.app"
        )

    # Restart against the same SQLite directory without duplicating documents or runs.
    with TestClient(create_app(settings)) as second_boot:
        health2 = second_boot.get("/health").json()
        assert health2["documents_count"] == 2
        runs2 = second_boot.get("/api/research/runs").json()["runs"]
        assert len(runs2) == 1
