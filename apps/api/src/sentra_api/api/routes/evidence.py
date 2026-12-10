"""Document provenance and point-in-time evidence endpoints."""

from fastapi import APIRouter, HTTPException, Query, status

from sentra_api.api.deps import ServicesDep
from sentra_api.atlas.parsers import MalformedDocumentError
from sentra_api.contracts.api import (
    DocumentDetailResponse,
    EvidenceItem,
    EvidenceQueryResponse,
    FactDetailResponse,
    FactReviewRecord,
    FactReviewRequest,
    FactReviewResponse,
)
from sentra_api.contracts.atlas import CutoffMode
from sentra_api.contracts.temporal import parse_as_of_cutoff
from sentra_api.storage.sqlite import FactReviewUnitMismatchError

router = APIRouter(prefix="/api", tags=["evidence"])


@router.get("/documents/{document_version_id}", response_model=DocumentDetailResponse)
def get_document_version(
    document_version_id: str,
    services: ServicesDep,
) -> DocumentDetailResponse:
    doc = services.repo.get_document(document_version_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document version {document_version_id!r} not found",
        )
    facts = services.repo.list_facts_for_document(document_version_id)
    passages = services.repo.list_passages_for_document(document_version_id)
    return DocumentDetailResponse(
        document=doc,
        facts=facts,
        passages=passages,
        permissions=doc.permissions,
    )


@router.get("/evidence", response_model=EvidenceQueryResponse)
def query_evidence(
    services: ServicesDep,
    company_id: str | None = None,
    document_version_id: str | None = None,
    metric_key: str | None = None,
    reporting_scope: str | None = None,
    as_of: str | None = None,
    q: str | None = None,
    cutoff_mode: CutoffMode = "replay",
    include_unknown_publication_time: bool = Query(default=False),
) -> EvidenceQueryResponse:
    cutoff_dt = parse_as_of_cutoff(as_of)
    pairs, passages, excluded_unknown, excluded_cutoff = services.repo.query_evidence(
        company_id=company_id,
        document_version_id=document_version_id,
        metric_key=metric_key,
        reporting_scope=reporting_scope,
        cutoff=cutoff_dt,
        cutoff_mode=cutoff_mode,
        include_unknown_publication_time=include_unknown_publication_time,
        query=q,
    )
    items = [
        EvidenceItem(
            fact=fact,
            document=doc,
            data_mode="DEMO DATA" if doc.is_synthetic else "GENUINE FILING",
        )
        for fact, doc in pairs
    ]
    return EvidenceQueryResponse(
        company_id=company_id,
        as_of=as_of,
        cutoff_mode=cutoff_mode,
        include_unknown_publication_time=include_unknown_publication_time,
        excluded_unknown_publication_count=excluded_unknown,
        excluded_cutoff_count=excluded_cutoff,
        items=items,
        passages=passages,
    )


@router.get("/evidence/reviews", response_model=list[FactReviewRecord])
def list_fact_reviews(
    services: ServicesDep,
    company_id: str | None = None,
) -> list[FactReviewRecord]:
    return services.repo.list_fact_reviews(company_id=company_id)


@router.get("/evidence/{fact_id}", response_model=FactDetailResponse)
def get_evidence_fact(
    fact_id: str,
    services: ServicesDep,
) -> FactDetailResponse:
    result = services.repo.get_fact_with_document(fact_id)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Evidence fact {fact_id!r} not found",
        )
    fact, doc = result
    passages = [
        p
        for p in services.repo.list_passages_for_document(doc.document_version_id)
        if p.page_number == fact.locator.page
    ]
    return FactDetailResponse(
        fact=fact,
        document=doc,
        passages=passages,
        data_mode="DEMO DATA" if doc.is_synthetic else "GENUINE FILING",
    )


@router.post("/evidence/{fact_id}/review", response_model=FactReviewResponse)
def review_evidence_fact(
    fact_id: str,
    payload: FactReviewRequest,
    services: ServicesDep,
) -> FactReviewResponse:
    try:
        result = services.repo.review_fact(fact_id, payload)
    except FactReviewUnitMismatchError as exc:
        raise MalformedDocumentError(str(exc)) from exc
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Evidence fact {fact_id!r} not found",
        )
    fact, review = result
    return FactReviewResponse(fact=fact, review=review)
