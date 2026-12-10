"""Inspect factual report versions and submit document or scenario events."""

from fastapi import APIRouter

from sentra_api.api.deps import ServicesDep
from sentra_api.contracts.phase7 import ShockEvent, ShockSubmission, VaultSnapshot

router = APIRouter(prefix="/api/vault/reports", tags=["Vault and ShockLab"])


@router.get("/{report_id}/versions")
def versions(report_id: str, services: ServicesDep) -> list[VaultSnapshot]:
    return services.vault.versions(report_id)


@router.get("/{report_id}/events")
def events(report_id: str, services: ServicesDep) -> list[ShockEvent]:
    return services.vault.events(report_id)


@router.post("/{report_id}/events")
def submit(report_id: str, payload: ShockSubmission, services: ServicesDep) -> ShockEvent:
    return services.vault.submit(report_id, payload)
