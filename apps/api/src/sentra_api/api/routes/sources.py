"""Source registry and provider availability endpoints."""

from fastapi import APIRouter

from sentra_api.api.deps import ServicesDep
from sentra_api.config import SentraSettings
from sentra_api.contracts.api import SourceStatusResponse
from sentra_api.storage.sqlite import SentraRepository

router = APIRouter(prefix="/api/sources", tags=["sources"])


def resolve_provider_statuses(
    repo: SentraRepository,
    settings: SentraSettings,
) -> SourceStatusResponse:
    """Resolve stored provider health alongside configured runtime credentials."""
    providers, events, counts = repo.list_source_statuses()
    adjusted = []
    for p in providers:
        if (
            p.provider_id == "model-provider"
            and p.status == "unconfigured"
            and settings.resolved_model_api_key()
            and settings.model_base_url
        ):
            adjusted.append(
                p.model_copy(
                    update={
                        "status": "healthy",
                        "last_error_code": None,
                        "last_error_message": f"Configured model: {settings.model_name}",
                    }
                )
            )
        elif (
            p.provider_id == "sec-edgar"
            and p.status == "unconfigured"
            and settings.sec_user_agent
        ):
            adjusted.append(
                p.model_copy(
                    update={
                        "status": "healthy",
                        "last_error_code": None,
                        "last_error_message": None,
                    }
                )
            )
        else:
            adjusted.append(p)
    has_outage = any(p.status in {"unavailable", "degraded"} for p in adjusted)
    return SourceStatusResponse(
        overall_status="degraded" if has_outage else "ok",
        documents_total=counts["total"],
        synthetic_documents_count=counts["synthetic"],
        genuine_documents_count=counts["genuine"],
        unknown_publication_time_count=counts["unknown_pub"],
        providers=adjusted,
        recent_import_events=events,
    )


@router.get("/status", response_model=SourceStatusResponse)
def get_sources_status(services: ServicesDep) -> SourceStatusResponse:
    return resolve_provider_statuses(services.repo, services.settings)
