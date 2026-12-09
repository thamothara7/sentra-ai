"""Health check endpoints."""

import sqlite3
from datetime import UTC, datetime

from fastapi import APIRouter, Response, status

from sentra_api.api.deps import ServicesDep
from sentra_api.contracts.api import HealthResponse

router = APIRouter(tags=["health"])


def _check_health(services: ServicesDep, response: Response) -> HealthResponse:
    now = datetime.now(UTC)
    try:
        sqlite_ver, docs, facts = services.repo.health_check()
        return HealthResponse(
            status="ok",
            database_status="connected",
            sqlite_version=sqlite_ver,
            documents_count=docs,
            facts_count=facts,
            checked_at=now,
        )
    except sqlite3.Error:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthResponse(
            status="degraded",
            database_status="error",
            sqlite_version=None,
            documents_count=0,
            facts_count=0,
            checked_at=now,
        )


@router.get("/health", response_model=HealthResponse)
def get_health_root(response: Response, services: ServicesDep) -> HealthResponse:
    return _check_health(services, response)


@router.get("/api/health", response_model=HealthResponse)
def get_health_api(response: Response, services: ServicesDep) -> HealthResponse:
    return _check_health(services, response)
