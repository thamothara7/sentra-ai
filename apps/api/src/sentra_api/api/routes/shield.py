"""Shield endpoints: source eligibility, screening, and review overrides."""

from fastapi import APIRouter, HTTPException, status

from sentra_api.api.deps import ServicesDep
from sentra_api.atlas.parsers import MalformedDocumentError
from sentra_api.contracts.phase4 import (
    ReviewOutcome,
    ShieldDecision,
    ShieldMetricsResponse,
    ShieldOutcome,
    ShieldReviewRequest,
)

router = APIRouter(prefix="/api/shield", tags=["shield"])


@router.post("/evaluate/{document_version_id}", response_model=ShieldDecision)
def evaluate_document(document_version_id: str, services: ServicesDep) -> ShieldDecision:
    try:
        return services.shield.evaluate_document(document_version_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/decisions", response_model=list[ShieldDecision])
def list_decisions(
    services: ServicesDep,
    company_id: str | None = None,
    decision: ShieldOutcome | None = None,
    review_outcome: ReviewOutcome | None = None,
) -> list[ShieldDecision]:
    return services.phase4_repo.list_shield_decisions(
        company_id=company_id,
        decision=decision,
        review_outcome=review_outcome,
    )


@router.get("/metrics", response_model=ShieldMetricsResponse)
def get_metrics(services: ServicesDep, company_id: str | None = None) -> ShieldMetricsResponse:
    return services.shield.get_metrics(company_id=company_id)


@router.post("/reviews/{decision_id}", response_model=ShieldDecision)
def review_decision(
    decision_id: str,
    payload: ShieldReviewRequest,
    services: ServicesDep,
) -> ShieldDecision:
    try:
        updated = services.shield.review_decision(
            decision_id=decision_id,
            review_outcome=payload.review_outcome,
            reviewed_by=payload.reviewed_by,
            review_notes=payload.review_notes,
            override_decision=payload.override_decision,
        )
    except ValueError as exc:
        raise MalformedDocumentError(str(exc)) from exc
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Shield decision {decision_id!r} not found",
        )
    return updated
