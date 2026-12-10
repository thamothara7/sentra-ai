"""Shared pytest fixtures for Sentra API integration tests."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from sentra_api.api.app import create_app
from sentra_api.config import SentraSettings


@pytest.fixture()
def fixtures_dir() -> Path:
    return Path(__file__).resolve().parents[1] / "fixtures" / "synthetic_twin"


@pytest.fixture()
def settings(tmp_path: Path) -> SentraSettings:
    return SentraSettings(
        data_dir=tmp_path / "sentra_data",
        max_import_bytes=1024 * 1024,
        provider_timeout_seconds=1.0,
        provider_max_retries=1,
    )


@pytest.fixture()
def client(settings: SentraSettings) -> TestClient:
    app = create_app(settings=settings)
    return TestClient(app)


@pytest.fixture()
def client_factory(
    settings: SentraSettings,
) -> Callable[[Any, SentraSettings | None], TestClient]:
    def _build(handler: Any, override_settings: SentraSettings | None = None) -> TestClient:
        transport = httpx.MockTransport(handler)
        app = create_app(settings=override_settings or settings, transport=transport)
        return TestClient(app)

    return _build
