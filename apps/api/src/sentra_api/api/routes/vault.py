"""Inspect factual report versions and submit document or scenario events."""

from fastapi import APIRouter, Query

from sentra_api.api.deps import ServicesDep
from sentra_api.contracts.phase7 import (
    ShockEvent,
    ShockSubmission,
    VaultCompareResponse,
    VaultReportSummary,
    VaultSnapshot,
)

router = APIRouter(prefix="/api/vault/reports", tags=["Vault and ShockLab"])


@router.get("", response_model=list[VaultReportSummary])
def list_reports(services: ServicesDep) -> list[VaultReportSummary]:
    return services.vault.list_reports()


@router.get("/{report_id}/versions", response_model=list[VaultSnapshot])
def versions(report_id: str, services: ServicesDep) -> list[VaultSnapshot]:
    return services.vault.versions(report_id)


@router.get("/{report_id}/compare", response_model=VaultCompareResponse)
def compare_versions(
    report_id: str,
    services: ServicesDep,
    from_version: int = Query(default=1, ge=1),
    to_version: int = Query(default=2, ge=1),
) -> VaultCompareResponse:
    return services.vault.compare_versions(
        report_id, from_version=from_version, to_version=to_version
    )


@router.get("/{report_id}/events", response_model=list[ShockEvent])
def events(report_id: str, services: ServicesDep) -> list[ShockEvent]:
    return services.vault.events(report_id)


@router.get("/{report_id}/events/{event_id}", response_model=ShockEvent)
def event_detail(report_id: str, event_id: str, services: ServicesDep) -> ShockEvent:
    return services.vault.event_detail(report_id, event_id)


@router.post("/{report_id}/events", response_model=ShockEvent)
def submit(report_id: str, payload: ShockSubmission, services: ServicesDep) -> ShockEvent:
    return services.vault.submit(report_id, payload)
