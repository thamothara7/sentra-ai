"""Unified Intelligence Feed and Quarantine queue endpoints."""

from fastapi import APIRouter, Query

from sentra_api.api.deps import ServicesDep
from sentra_api.atlas.parsers import MalformedDocumentError
from sentra_api.contracts.api import FeedEventKind, FeedResponse
from sentra_api.contracts.temporal import parse_as_of_cutoff
from sentra_api.storage.sqlite import QUARANTINED_FEED_DISPOSITIONS

router = APIRouter(prefix="/api/feed", tags=["feed"])


@router.get("", response_model=FeedResponse)
def get_intelligence_feed(
    services: ServicesDep,
    company_id: str | None = None,
    kind: FeedEventKind | None = None,
    quarantined_only: bool = Query(default=False),
    from_date: str | None = None,
    to_date: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
) -> FeedResponse:
    try:
        from_dt = parse_as_of_cutoff(from_date)
        to_dt = parse_as_of_cutoff(to_date)
    except ValueError as exc:
        raise MalformedDocumentError(str(exc)) from exc

    all_matching = services.repo.list_intelligence_feed(
        company_id=company_id,
        kind=kind,
        quarantined_only=quarantined_only,
        from_cutoff=from_dt,
        to_cutoff=to_dt,
        limit=None,
    )
    quarantined_count = sum(
        1 for item in all_matching if item.disposition in QUARANTINED_FEED_DISPOSITIONS
    )
    return FeedResponse(
        total=len(all_matching),
        quarantined_count=quarantined_count,
        items=all_matching[:limit],
    )
