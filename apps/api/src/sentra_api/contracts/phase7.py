"""Immutable report snapshots and typed ShockLab submissions."""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from sentra_api.contracts.phase4 import ShieldDecision
from sentra_api.contracts.phase5 import (
    GrowthCalculationResult,
    ResearchReportRecord,
    VerifiedReportClaim,
)
from sentra_api.contracts.phase6 import PaperRiskRequest, PaperRiskResponse


class ShockSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    parent_version: int = Field(ge=1)
    idempotency_key: str = Field(min_length=1, max_length=128)
    as_of: str
    document_version_id: str | None = Field(default=None, min_length=1)
    unverified_note: str | None = Field(default=None, min_length=1, max_length=8000)
    scenario: PaperRiskRequest | None = None

    @model_validator(mode="after")
    def one_input(self) -> "ShockSubmission":
        if (
            sum(
                value is not None
                for value in (self.scenario, self.unverified_note, self.document_version_id)
            )
            != 1
        ):
            raise ValueError(
                "Supply one Atlas document, one unverified note or one hypothetical paper scenario."
            )
        return self


class VaultSnapshot(BaseModel):
    report_id: str
    version: int
    company_id: str
    question: str
    data_mode: Literal["DEMO DATA", "GENUINE FILING", "MIXED"]
    as_of: str | None
    accepted_claims: list[VerifiedReportClaim]
    growth_calculation: GrowthCalculationResult
    source_document_ids: list[str]
    published_at: datetime
    initiating_event_id: str | None = None

    @classmethod
    def original(cls, report: ResearchReportRecord) -> "VaultSnapshot":
        return cls(
            report_id=report.report_id,
            version=1,
            company_id=report.company_id,
            question=report.question,
            data_mode=report.data_mode,
            as_of=report.source_snapshot.as_of,
            accepted_claims=report.accepted_claims,
            growth_calculation=report.growth_calculation,
            source_document_ids=report.source_snapshot.eligible_document_ids,
            published_at=report.published_at,
        )


class ShockEvent(BaseModel):
    event_id: str
    report_id: str
    parent_version: int
    as_of: str
    created_at: datetime
    elapsed_ms: float = 0
    outcome: Literal["revised", "quarantined", "rejected", "no_change", "scenario"]
    reason: str
    shield_decision: ShieldDecision | None = None
    rerun_scope: Literal["affected_dependants", "full_rerun_required", "none"] = "none"
    affected_claim_ids: list[str] = Field(default_factory=list)
    revised_claim_ids: list[str] = Field(default_factory=list)
    superseded_fact_ids: list[str] = Field(default_factory=list)
    corroborating_document_ids: list[str] = Field(default_factory=list)
    new_version: int | None = None
    before: GrowthCalculationResult | None = None
    after: GrowthCalculationResult | None = None
    change_percentage_points: Decimal | None = None
    scenario: PaperRiskRequest | None = None
    simulation: PaperRiskResponse | None = None


class VaultReportSummary(BaseModel):
    report_id: str
    run_id: str
    company_id: str
    question: str
    data_mode: Literal["DEMO DATA", "GENUINE FILING", "MIXED"]
    latest_version: int
    versions_count: int
    as_of: str | None = None
    published_at: datetime


class VaultCompareClaimChange(BaseModel):
    claim_key: str
    status: Literal["changed", "added", "withdrawn", "unchanged"]
    previous_claim_id: str | None = None
    current_claim_id: str | None = None
    previous_statement: str | None = None
    current_statement: str | None = None
    previous_value: Decimal | None = None
    current_value: Decimal | None = None
    unit: str | None = None
    change_percentage_points: Decimal | None = None


class VaultCompareResponse(BaseModel):
    report_id: str
    company_id: str
    question: str
    data_mode: Literal["DEMO DATA", "GENUINE FILING", "MIXED"]
    from_version: int
    to_version: int
    available_versions: list[VaultSnapshot]
    left_snapshot: VaultSnapshot | None = None
    right_snapshot: VaultSnapshot | None = None
    initiating_event: ShockEvent | None = None
    changed_claims: list[VaultCompareClaimChange] = Field(default_factory=list)
    unavailable_reason: str | None = None
