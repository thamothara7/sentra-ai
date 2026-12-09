"""Lens endpoints: issuer- and cutoff-scoped evidence bundle retrieval."""

from fastapi import APIRouter

from sentra_api.api.deps import ServicesDep
from sentra_api.contracts.phase4 import EvidenceBundle, LensQueryRequest

router = APIRouter(prefix="/api/lens", tags=["lens"])


@router.post("/retrieve", response_model=EvidenceBundle)
def retrieve_evidence_bundle(
    payload: LensQueryRequest,
    services: ServicesDep,
) -> EvidenceBundle:
    return services.lens.retrieve_bundle(payload)
