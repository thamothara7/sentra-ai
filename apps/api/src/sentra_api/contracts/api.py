"""Typed API request and response contracts for Sentra backend endpoints."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from sentra_api.contracts.atlas import (
    CutoffMode,
    DocumentVersion,
    FinancialFact,
    PassageRecord,
    PermissionMatrix,
    ProviderHealth,
    SourceManifest,
)


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    service: str = "sentra-api"
    version: str = "0.1.0"
    database_status: Literal["connected", "error"]
    sqlite_version: str | None = None
    documents_count: int = 0
    facts_count: int = 0
    checked_at: datetime


class SourceStatusItem(BaseModel):
    provider_id: str
    provider_name: str
    provider_kind: Literal["document_source", "model_provider", "price_feed"]
    status: ProviderHealth
    last_checked_at: datetime
    last_success_at: datetime | None = None
    last_error_code: str | None = None
    last_error_message: str | None = None
    terms_summary: str


class ImportEventSummary(BaseModel):
    event_id: str
    idempotency_key: str | None = None
    document_version_id: str | None = None
    company_id: str | None = None
    provider: str | None = None
    outcome: str
    detail: str
    created_at: datetime


class SourceStatusResponse(BaseModel):
    overall_status: Literal["ok", "degraded"]
    documents_total: int
    synthetic_documents_count: int
    genuine_documents_count: int
    unknown_publication_time_count: int
    providers: list[SourceStatusItem]
    recent_import_events: list[ImportEventSummary]


class CompanySummary(BaseModel):
    company_id: str
    legal_name: str
    display_name: str
    ticker: str | None = None
    exchange: str | None = None
    document_versions_count: int
    facts_count: int
    scopes: list[str]
    has_synthetic_data: bool
    has_genuine_data: bool


class CompanyListResponse(BaseModel):
    companies: list[CompanySummary]


class ShieldDecisionRef(BaseModel):
    decision_id: str
    document_version_id: str
    decision: str
    reason_code: str
    reason_detail: str
    review_outcome: str
    needed_corroboration: str | None = None
    decided_at: datetime


class CompanyDetailResponse(BaseModel):
    company_id: str
    legal_name: str
    display_name: str
    ticker: str | None = None
    exchange: str | None = None
    cik: str | None = None
    cin: str | None = None
    documents: list[DocumentVersion]
    facts_count: int
    shield_decisions: list[ShieldDecisionRef] = Field(default_factory=list)
    last_snapshot_at: datetime | None = None


class EvidenceItem(BaseModel):
    fact: FinancialFact
    document: DocumentVersion
    data_mode: Literal["DEMO DATA", "GENUINE FILING"]


class EvidenceQueryResponse(BaseModel):
    company_id: str | None = None
    as_of: str | None = None
    cutoff_mode: CutoffMode = "replay"
    include_unknown_publication_time: bool = False
    excluded_unknown_publication_count: int = 0
    excluded_cutoff_count: int = 0
    items: list[EvidenceItem]
    passages: list[PassageRecord] = Field(default_factory=list)


class FactDetailResponse(BaseModel):
    fact: FinancialFact
    document: DocumentVersion
    passages: list[PassageRecord]
    data_mode: Literal["DEMO DATA", "GENUINE FILING"]


class DocumentDetailResponse(BaseModel):
    document: DocumentVersion
    facts: list[FinancialFact]
    passages: list[PassageRecord]
    permissions: PermissionMatrix


class JsonImportRequest(BaseModel):
    """Structured import request with manifest and UTF-8 document text or base64 bytes."""

    manifest: SourceManifest
    media_type: Literal["text/html", "application/pdf", "application/json", "text/plain"]
    content_utf8: str | None = None
    content_base64: str | None = None
    idempotency_key: str | None = None


class RemoteFetchImportRequest(BaseModel):
    """Import request using a restricted provider adapter to fetch authorized bytes."""

    manifest: SourceManifest
    provider_id: str
    url: str
    idempotency_key: str | None = None


class Sec6KImportRequest(BaseModel):
    """Import request for an authorized SEC EDGAR Form 6-K filing."""

    cik: str = "0001067491"
    accession_number: str | None = None
    exhibit_name: str | None = None
    idempotency_key: str | None = None


class ErrorDetailResponse(BaseModel):
    error_code: str
    message: str
    details: dict[str, Any] = Field(default_factory=dict)


class FactReviewRequest(BaseModel):
    """Reviewer audit confirming or rejecting a candidate extracted fact cell."""

    review_outcome: Literal["confirmed_checked", "rejected_candidate"]
    expected_currency: str
    expected_unit_scale: str
    reviewed_by: str
    review_notes: str

    @field_validator("expected_currency", "expected_unit_scale", "reviewed_by", "review_notes")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("field must not be empty")
        return cleaned


class FactReviewRecord(BaseModel):
    review_id: str
    fact_id: str
    document_version_id: str
    company_id: str
    review_outcome: Literal["confirmed_checked", "rejected_candidate"]
    expected_currency: str
    expected_unit_scale: str
    reviewed_by: str
    review_notes: str
    reviewed_at: datetime


class FactReviewResponse(BaseModel):
    fact: FinancialFact
    review: FactReviewRecord


FeedEventKind = Literal["import", "shield", "shock", "run", "fact_review"]


class FeedItem(BaseModel):
    item_id: str
    kind: FeedEventKind
    company_id: str | None = None
    title: str
    disposition: str
    reason: str
    sentiment_polarity: str | None = None
    document_version_id: str | None = None
    run_id: str | None = None
    report_id: str | None = None
    decision_id: str | None = None
    review_outcome: str | None = None
    needed_corroboration: str | None = None
    provider: str | None = None
    data_mode: str | None = None
    excerpt_preview: str | None = None
    occurred_at: datetime


class FeedResponse(BaseModel):
    total: int
    quarantined_count: int
    items: list[FeedItem]
