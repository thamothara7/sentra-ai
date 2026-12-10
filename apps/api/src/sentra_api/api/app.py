"""FastAPI application factory and boundary exception handlers."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from sentra_api.api.auth import ApiTokenMiddleware
from sentra_api.api.deps import build_services
from sentra_api.api.routes import (
    analytics,
    companies,
    evaluation,
    evidence,
    feed,
    graph,
    health,
    imports,
    lens,
    research,
    shield,
    sources,
    vault,
    verifier,
)
from sentra_api.atlas.parsers import MalformedDocumentError
from sentra_api.atlas.providers import ProviderUnavailableError
from sentra_api.atlas.service import UnauthorizedImportError
from sentra_api.config import SentraSettings
from sentra_api.contracts.api import ErrorDetailResponse
from sentra_api.council.service import InvalidRunResumeError
from sentra_api.demo_seed import seed_demo_workspace
from sentra_api.storage.sqlite import IdempotencyConflictError
from sentra_api.vault.service import VaultNotFound


def create_app(
    settings: SentraSettings | None = None,
    transport: httpx.BaseTransport | None = None,
) -> FastAPI:
    """Create a configured FastAPI application for Sentra."""
    cfg = settings or SentraSettings()
    services = build_services(settings=cfg, transport=transport)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if cfg.auto_seed_demo:
            _, docs_count, _ = services.repo.health_check()
            existing_prices = (
                services.phase6_repo.list_prices(company_id="company-a-synthetic")
                if cfg.auto_seed_prices
                else []
            )
            if docs_count == 0 or (cfg.auto_seed_prices and not existing_prices):
                seed_demo_workspace(services, include_prices=cfg.auto_seed_prices)
        yield

    app = FastAPI(
        title="Sentra API",
        version="0.1.0",
        description="Modular monolith backend and Atlas provenance store for Sentra.",
        lifespan=lifespan,
    )
    app.state.services = services

    if cfg.api_access_token is not None:
        app.add_middleware(
            ApiTokenMiddleware,
            expected_token=cfg.api_access_token.get_secret_value(),
        )

    origins = [origin.strip() for origin in cfg.cors_origins.split(",") if origin.strip()]
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["*"],
        )

    @app.exception_handler(MalformedDocumentError)
    async def handle_malformed(
        _request: Request, exc: MalformedDocumentError
    ) -> JSONResponse:
        body = ErrorDetailResponse(
            error_code="malformed_input",
            message=str(exc),
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content=body.model_dump(mode="json"),
        )

    @app.exception_handler(UnauthorizedImportError)
    async def handle_unauthorized(
        _request: Request, exc: UnauthorizedImportError
    ) -> JSONResponse:
        body = ErrorDetailResponse(
            error_code="unauthorized_import",
            message=str(exc),
        )
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content=body.model_dump(mode="json"),
        )

    @app.exception_handler(IdempotencyConflictError)
    async def handle_conflict(
        _request: Request, exc: IdempotencyConflictError
    ) -> JSONResponse:
        body = ErrorDetailResponse(
            error_code="idempotency_conflict",
            message=str(exc),
        )
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=body.model_dump(mode="json"),
        )

    @app.exception_handler(ProviderUnavailableError)
    async def handle_provider_error(
        _request: Request, exc: ProviderUnavailableError
    ) -> JSONResponse:
        body = ErrorDetailResponse(
            error_code=exc.error_code,
            message=exc.message,
            details={"provider_id": exc.provider_id},
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=body.model_dump(mode="json"),
        )

    @app.exception_handler(InvalidRunResumeError)
    async def handle_invalid_resume(
        _request: Request, exc: InvalidRunResumeError
    ) -> JSONResponse:
        code = (
            status.HTTP_404_NOT_FOUND
            if "not found" in str(exc).lower()
            else status.HTTP_409_CONFLICT
        )
        body = ErrorDetailResponse(error_code="invalid_run_resume", message=str(exc))
        return JSONResponse(status_code=code, content=body.model_dump(mode="json"))

    @app.exception_handler(VaultNotFound)
    async def vault_missing(_request: Request, exc: VaultNotFound) -> JSONResponse:
        body = ErrorDetailResponse(error_code="vault_not_found", message=str(exc))
        return JSONResponse(status_code=404, content=body.model_dump(mode="json"))

    app.include_router(vault.router)
    app.include_router(health.router)
    app.include_router(sources.router)
    app.include_router(imports.router)
    app.include_router(companies.router)
    app.include_router(evidence.router)
    app.include_router(shield.router)
    app.include_router(lens.router)
    app.include_router(verifier.router)
    app.include_router(graph.router)
    app.include_router(research.router)
    app.include_router(analytics.router)
    app.include_router(evaluation.router)
    app.include_router(feed.router)
    return app
