"""Unified Intelligence Feed and Quarantine queue endpoints."""

from fastapi import APIRouter, Query

from sentra_api.api.deps import ServicesDep
from sentra_api.contracts.api import FeedEventKind, FeedResponse

router = APIRouter(prefix="/api/feed", tags=["feed"])


@router.get("", response_model=FeedResponse)
def get_intelligence_feed(
    services: ServicesDep,
    company_id: str | None = None,
    kind: FeedEventKind | None = None,
    quarantined_only: bool = Query(default=False),
    limit: int = Query(default=100, ge=1, le=500),
) -> FeedResponse:
    items = services.repo.list_intelligence_feed(
        company_id=company_id,
        kind=kind,
        quarantined_only=quarantined_only,
        limit=limit,
    )
    quarantined_count = sum(
        1
        for item in items
        if item.disposition in {"quarantined", "rejected", "rejected_candidate"}
    )
    return FeedResponse(
        total=len(items),
        quarantined_count=quarantined_count,
        items=items,
    )
