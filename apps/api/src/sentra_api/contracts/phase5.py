"""Typed contracts for Quant growth receipts, Council roles, checkpoints, and reports."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from sentra_api.contracts.atlas import CutoffMode, ReportingScope
from sentra_api.contracts.phase4 import CandidateClaim, VerificationDecision

CouncilRole = Literal["bull", "bear", "skeptic", "judge"]
RunStatus = Literal[
    "running",
    "paused",
    "published",
    "insufficient_evidence",
    "failed",
]
ExecutionMode = Literal["fixture_only", "authorized_live"]
ProviderModeRequest = Literal["auto", "fixture_only", "live_required"]


class GrowthCalculationResult(BaseModel):
    """Deterministic Quant growth receipt or explicit unavailable reason."""

    status: Literal["computed", "unavailable"]
    formula_version: str = "pct_growth_v1"
    metric_key: str = "revenue"
    previous_fact_id: str | None = None
    current_fact_id: str | None = None
    previous_period: str | None = None
    current_period: str | None = None
    previous_value: Decimal | None = None
    current_value: Decimal | None = None
    unit: str | None = None
    percentage_change: Decimal | None = None
    unavailable_reason: str | None = None


class AnalystArgument(BaseModel):
    """Structured evidence-linked argument from Bull, Bear, or Skeptic."""

    role: Literal["bull", "bear", "skeptic"]
    status: Literal["submitted", "failed"] = "submitted"
    stance_summary: str
    argument: str
    assumptions: list[str] = Field(default_factory=list)
    evidence_fact_ids: list[str] = Field(default_factory=list)
    evidence_passage_ids: list[str] = Field(default_factory=list)
    counterargument: str
    open_questions: list[str] = Field(default_factory=list)


class OpenQuestion(BaseModel):
    """Explicit unresolved question surfaced when evidence is insufficient."""

    question_id: str
    question: str
    status: Literal["insufficient_evidence"] = "insufficient_evidence"
    reason: str
    needed_evidence: str


class JudgeSynthesis(BaseModel):
    """Judge synthesis proposing candidate claims and identifying disagreement."""

    executive_summary: str
    disagreement_summary: str
    proposed_claims: list[CandidateClaim] = Field(default_factory=list)
    open_questions: list[OpenQuestion] = Field(default_factory=list)


class ModelExecutionMetadata(BaseModel):
    """Recorded provider/model identifiers and execution mode (credentials excluded)."""

    execution_mode: ExecutionMode
    provider_id: str
    model_id: str
    call_budget: int
    calls_used: int
    revisions_used: int
    max_tokens: int
    timeout_seconds: float


class RunEvent(BaseModel):
    """Ordered durable run progress event for inspection and reconnect."""

    event_id: str
    run_id: str
    sequence: int = Field(ge=1)
    stage: str
    status: Literal["info", "completed", "paused", "warning", "failed"]
    detail: str
    created_at: datetime


class SourceSnapshot(BaseModel):
    """Immutable snapshot of eligible and excluded sources bound to a run."""

    bundle_id: str
    company_id: str
    as_of: str | None
    cutoff_mode: CutoffMode
    reporting_scope: ReportingScope
    eligible_document_ids: list[str]
    independent_origin_count: int
    excluded_quarantined_ids: list[str]
    excluded_cutoff_count: int
    excluded_unknown_publication_count: int
    data_mode: Literal["DEMO DATA", "GENUINE FILING", "MIXED"]


class VerifiedReportClaim(BaseModel):
    """Published claim paired with its Verifier decision."""

    claim_id: str
    candidate: CandidateClaim
    verification: VerificationDecision


class ResearchReportRecord(BaseModel):
    """Persisted end-to-end research report backed by verified claims and provenance."""

    report_id: str
    run_id: str
    company_id: str
    version: str = "v1"
    question: str
    data_mode: Literal["DEMO DATA", "GENUINE FILING", "MIXED"]
    execution_mode: ExecutionMode
    executive_summary: str
    disagreement_summary: str
    growth_calculation: GrowthCalculationResult
    accepted_claims: list[VerifiedReportClaim]
    open_questions: list[OpenQuestion]
    arguments: list[AnalystArgument]
    source_snapshot: SourceSnapshot
    model_metadata: ModelExecutionMetadata
    published_at: datetime


class CreateResearchRunRequest(BaseModel):
    """Start a bounded, checkpointed Council research run."""

    company_id: str
    question: str = "How did revenue change, and did profitability improve?"
    as_of: str | None = None
    cutoff_mode: CutoffMode = "replay"
    reporting_scope: ReportingScope = "Consolidated"
    provider_mode: ProviderModeRequest = "auto"
    call_budget: int = Field(default=6, ge=1, le=10)
    idempotency_key: str | None = None
    stop_after_stage: Literal["bull", "bear", "skeptic", "judge"] | None = None
    async_execution: bool = False

    @field_validator("company_id", "question")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("field must not be empty")
        return cleaned


class ResearchRunSummary(BaseModel):
    run_id: str
    company_id: str
    question: str
    as_of: str | None
    cutoff_mode: CutoffMode
    reporting_scope: ReportingScope
    status: RunStatus
    execution_mode: ExecutionMode | None = None
    report_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class ResearchRunDetailResponse(BaseModel):
    run: ResearchRunSummary
    source_snapshot: SourceSnapshot | None = None
    growth_calculation: GrowthCalculationResult | None = None
    model_metadata: ModelExecutionMetadata | None = None
    arguments: list[AnalystArgument] = Field(default_factory=list)
    judge_synthesis: JudgeSynthesis | None = None
    events: list[RunEvent] = Field(default_factory=list)
    report: ResearchReportRecord | None = None
    checkpoint_state: dict[str, Any] = Field(default_factory=dict)


class ResearchRunListResponse(BaseModel):
    runs: list[ResearchRunSummary]
