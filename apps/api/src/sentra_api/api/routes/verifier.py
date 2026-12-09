"""Verifier endpoints: candidate claim verification and mistaken-decision tracking."""

from fastapi import APIRouter, HTTPException, status

from sentra_api.api.deps import ServicesDep
from sentra_api.contracts.phase4 import (
    CandidateClaim,
    ShieldReviewRequest,
    VerificationDecision,
    VerificationResponse,
    VerifierDecisionListResponse,
)

router = APIRouter(prefix="/api/verifier", tags=["verifier"])


@router.post("/verify", response_model=VerificationResponse)
def verify_candidate_claim(
    payload: CandidateClaim,
    services: ServicesDep,
) -> VerificationResponse:
    return services.verifier.verify_claim(payload)


@router.get("/decisions", response_model=VerifierDecisionListResponse)
def list_verification_decisions(
    services: ServicesDep,
    company_id: str | None = None,
) -> VerifierDecisionListResponse:
    return services.verifier.list_decisions(company_id=company_id)


@router.post("/reviews/{decision_id}", response_model=VerificationDecision)
def review_verification_decision(
    decision_id: str,
    payload: ShieldReviewRequest,
    services: ServicesDep,
) -> VerificationDecision:
    updated = services.verifier.review_decision(
        decision_id=decision_id,
        review_outcome=payload.review_outcome,
        reviewed_by=payload.reviewed_by,
        review_notes=payload.review_notes,
    )
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Verification decision {decision_id!r} not found",
        )
    return updated
