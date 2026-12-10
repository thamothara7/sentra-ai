"""Typed domain contracts for Atlas ingestion, provenance, and evidence."""

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

PermissionLevel = Literal["allowed", "restricted", "denied", "unknown"]
PublicationTimeStatus = Literal["known", "unknown"]
ReportingScope = Literal["Consolidated", "Standalone", "Other"]
MediaType = Literal["text/html", "application/pdf", "application/json", "text/plain"]
ProviderHealth = Literal["healthy", "degraded", "unavailable", "unconfigured"]
CutoffMode = Literal["replay", "public"]
SourceTrustTier = Literal[
    "primary_filing",
    "exchange_disclosure",
    "official_macro",
    "syndicated_news",
    "unverified_rumour",
    "synthetic_twin",
    "hypothetical_scenario",
]

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")


def _require_tz(value: datetime | None, field_name: str) -> datetime | None:
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        raise ValueError(f"{field_name} must include an explicit timezone offset")
    return value


class PermissionMatrix(BaseModel):
    """Explicit rights recorded separately per downstream action."""

    retrieval: PermissionLevel = "unknown"
    retention: PermissionLevel = "unknown"
    excerpt_display: PermissionLevel = "unknown"
    model_processing: PermissionLevel = "unknown"
    public_export: PermissionLevel = "unknown"
    notes: str | None = None


class IssuerInput(BaseModel):
    """Issuer identity metadata supplied in a source manifest."""

    company_id: str
    legal_name: str
    display_name: str
    ticker: str | None = None
    exchange: str | None = None
    cik: str | None = None
    cin: str | None = None

    @field_validator("company_id")
    @classmethod
    def _validate_company_id(cls, value: str) -> str:
        if not _SLUG_RE.match(value):
            raise ValueError("company_id must be lowercase alphanumeric/hyphen slug (1-64 chars)")
        return value

    @field_validator("legal_name", "display_name")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("field must not be empty")
        return cleaned


class PeriodDefinition(BaseModel):
    """Explicit reporting period bounds mapped from a table column header."""

    period_label: str
    period_start: date | None = None
    period_end: date

    @model_validator(mode="after")
    def _check_dates(self) -> "PeriodDefinition":
        if self.period_start is not None and self.period_start > self.period_end:
            raise ValueError("period_start cannot be after period_end")
        return self


class HandCheckedExpectation(BaseModel):
    """Verifier anchor confirming a hand-checked fact matches the parsed bytes."""

    metric_key: str
    period_label: str
    expected_value_decimal: Decimal
    expected_currency: str | None = None
    expected_unit_scale: str | None = None
    expected_page: int | None = None
    expected_table: int | None = None
    expected_row_contains: str | None = None
    expected_column_contains: str | None = None


class SourceManifest(BaseModel):
    """Authorized source manifest required for every Atlas import."""

    manifest_version: Literal["1.0"] = "1.0"
    document_id: str
    title: str
    filing_type: str = "financial_results"
    issuer: IssuerInput
    reporting_scope: ReportingScope
    accounting_standard: str | None = None
    period_label: str
    period_start: date | None = None
    period_end: date | None = None
    published_at: datetime | None = None
    publication_time_status: PublicationTimeStatus = "known"
    observed_at: datetime | None = None
    source_url: str | None = None
    provider: str
    usage_basis: str
    attribution: str
    is_synthetic: bool = False
    source_trust_tier: SourceTrustTier | None = None
    source_origin_id: str | None = None
    corroborated_by_document_ids: list[str] = Field(default_factory=list)
    default_currency: str = "INR"
    default_unit_scale: str = "crore"
    default_display_unit: str = "₹ crore"
    expected_sha256: str | None = None
    permissions: PermissionMatrix
    period_definitions: dict[str, PeriodDefinition] = Field(default_factory=dict)
    hand_checked_expectations: list[HandCheckedExpectation] = Field(default_factory=list)

    @field_validator("document_id")
    @classmethod
    def _validate_doc_id(cls, value: str) -> str:
        if not _SLUG_RE.match(value):
            raise ValueError("document_id must be lowercase alphanumeric/hyphen slug (1-64 chars)")
        return value

    @field_validator("title", "period_label", "provider", "usage_basis", "attribution")
    @classmethod
    def _require_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("field must not be empty")
        return cleaned

    @field_validator("expected_sha256")
    @classmethod
    def _validate_sha256(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _SHA256_RE.match(value):
            raise ValueError("expected_sha256 must be a 64-character hex SHA-256 digest")
        return value.lower()

    @model_validator(mode="after")
    def _validate_temporal_and_bounds(self) -> "SourceManifest":
        _require_tz(self.published_at, "published_at")
        _require_tz(self.observed_at, "observed_at")
        if self.published_at is None and self.publication_time_status != "unknown":
            raise ValueError(
                "publication_time_status must be 'unknown' when published_at is omitted"
            )
        if self.published_at is not None and self.publication_time_status != "known":
            raise ValueError(
                "publication_time_status must be 'known' when published_at is provided"
            )
        if (
            self.period_start is not None
            and self.period_end is not None
            and self.period_start > self.period_end
        ):
            raise ValueError("period_start cannot be after period_end")
        if not self.is_synthetic:
            for expectation in self.hand_checked_expectations:
                if not expectation.expected_currency or not expectation.expected_unit_scale:
                    raise ValueError(
                        "External hand-checked facts require expected_currency and expected_unit_scale"
                    )
                if (
                    expectation.expected_page is None
                    or expectation.expected_table is None
                    or not expectation.expected_row_contains
                    or not expectation.expected_column_contains
                ):
                    raise ValueError(
                        "External hand-checked facts require page, table, row and column locators"
                    )
        return self


class CellLocator(BaseModel):
    """Precise filing coordinates for a cited table cell."""

    page: int = Field(ge=1)
    table: int = Field(ge=1)
    table_title: str | None = None
    section: str | None = None
    row: str
    column: str
    cell_id: str
    excerpt: str


class FinancialFact(BaseModel):
    """Typed, unit-aware financial fact bound to an exact document version."""

    fact_id: str
    document_version_id: str
    company_id: str
    metric_key: str
    metric_label: str
    reporting_scope: ReportingScope
    period_label: str
    period_start: date | None = None
    period_end: date
    value_decimal: Decimal
    currency: str
    unit_scale: str
    display_unit: str
    locator: CellLocator
    is_hand_checked: bool = False
    excerpt_restricted: bool = False


class PassageRecord(BaseModel):
    """Extracted text passage with explicit provenance locator."""

    passage_id: str
    document_version_id: str
    company_id: str
    section: str
    page_number: int = Field(ge=1)
    paragraph_index: int = Field(ge=0)
    text_content: str
    excerpt_restricted: bool = False


class DocumentVersion(BaseModel):
    """Immutable imported document version with provenance and permissions."""

    document_version_id: str
    document_id: str
    version_number: int = Field(ge=1)
    version_label: str
    company_id: str
    title: str
    filing_type: str
    reporting_scope: ReportingScope
    accounting_standard: str | None = None
    period_label: str
    period_start: date | None = None
    period_end: date | None = None
    published_at: datetime | None = None
    publication_time_status: PublicationTimeStatus
    observed_at: datetime
    content_sha256: str
    byte_size: int = Field(ge=1)
    media_type: MediaType
    source_url: str | None = None
    provider: str
    usage_basis: str
    attribution: str
    is_synthetic: bool
    source_trust_tier: SourceTrustTier = "primary_filing"
    source_origin_id: str | None = None
    corroborated_by_document_ids: list[str] = Field(default_factory=list)
    permissions: PermissionMatrix
    extraction_status: Literal["completed", "partial", "failed"]
    created_at: datetime


class ImportResult(BaseModel):
    """Outcome of an Atlas document import request."""

    status: Literal["imported", "duplicate"]
    created: bool
    document_version: DocumentVersion
    facts_count: int
    passages_count: int
    hand_checked_facts_count: int
    facts: list[FinancialFact]
    message: str
