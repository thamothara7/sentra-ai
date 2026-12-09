"""Typed domain contracts for Shield, Lens, Verifier, and the Evidence Graph."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from sentra_api.contracts.atlas import (
    CutoffMode,
    DocumentVersion,
    FinancialFact,
    PassageRecord,
    ReportingScope,
)

ShieldOutcome = Literal["eligible", "quarantined", "rejected"]
SentimentPolarity = Literal["positive", "negative", "neutral"]
ReviewOutcome = Literal[
    "pending_review",
    "confirmed",
    "mistaken_quarantine",
    "mistaken_acceptance",
    "mistaken_rejection",
]
ClaimType = Literal[
    "factual_metric",
    "growth_calculation",
    "narrative_disclosure",
    "profitability_assessment",
]
VerificationStatus = Literal[
    "supported",
    "rejected",
    "insufficient_evidence",
    "needs_review",
]
GraphNodeType = Literal[
    "document_version",
    "fact",
    "passage",
    "calculation",
    "claim",
    "verification_decision",
]
GraphEdgeType = Literal[
    "DERIVED_FROM",
    "SUPPORTS",
    "CONTRADICTS",
    "QUALIFIES",
    "SUPERSEDES",
    "VERIFIED_BY",
]


class ShieldDecision(BaseModel):
    """Backend eligibility and screening decision separated from source sentiment."""

    decision_id: str
    document_version_id: str
    company_id: str
    decision: ShieldOutcome
    reason_code: str
    reason_detail: str
    origin_group_id: str
    injection_flags: list[str] = Field(default_factory=list)
    sentiment_polarity: SentimentPolarity = "neutral"
    needed_corroboration: str | None = None
    review_outcome: ReviewOutcome = "confirmed"
    reviewed_by: str | None = None
    review_notes: str | None = None
    decided_at: datetime


class ShieldReviewRequest(BaseModel):
    """Reviewer audit record for mistaken quarantine or mistaken acceptance tracking."""

    review_outcome: ReviewOutcome
    reviewed_by: str
    review_notes: str
    override_decision: ShieldOutcome | None = None

    @field_validator("reviewed_by", "review_notes")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("field must not be empty")
        return cleaned


class ShieldMetricsResponse(BaseModel):
    total_decisions: int
    eligible_count: int
    quarantined_count: int
    rejected_count: int
    mistaken_quarantines_count: int
    mistaken_acceptances_count: int
    decisions: list[ShieldDecision]


class LensQueryRequest(BaseModel):
    """Scoped point-in-time retrieval request."""

    company_id: str
    question: str
    as_of: str | None = None
    cutoff_mode: CutoffMode = "replay"
    reporting_scope: ReportingScope | None = None
    metric_key: str | None = None
    limit: int = Field(default=5, ge=1, le=50)


class RankedPassage(BaseModel):
    """Lexical BM25 hit scoped to eligible pre-cutoff documents only."""

    passage: PassageRecord
    document_version_id: str
    bm25_score: float
    rank: int
    origin_group_id: str


class ExcludedDocumentNotice(BaseModel):
    """Summary of an excluded or quarantined document withheld from factual retrieval."""

    document_version_id: str
    title: str
    exclusion_reason: str
    shield_decision: ShieldOutcome | None = None
    reason_code: str | None = None


class EvidenceBundle(BaseModel):
    """Immutable eligible evidence bundle supplied to downstream Council/Verifier."""

    bundle_id: str
    company_id: str
    question: str
    as_of: str | None = None
    cutoff_mode: CutoffMode
    retrieval_method: str = "scoped_okapi_bm25"
    semantic_search_enabled: bool = False
    eligible_documents: list[DocumentVersion]
    raw_sources_count: int
    independent_origin_count: int
    facts: list[FinancialFact]
    ranked_passages: list[RankedPassage]
    excluded_quarantined: list[ExcludedDocumentNotice]
    excluded_cutoff_count: int
    excluded_unknown_publication_count: int
    created_at: datetime


class CandidateClaim(BaseModel):
    """Untrusted proposed claim separated from backend verification decisions."""

    candidate_id: str | None = None
    claim_type: ClaimType
    company_id: str
    as_of: str | None = None
    cutoff_mode: CutoffMode = "replay"
    statement: str
    cited_fact_ids: list[str] = Field(default_factory=list)
    cited_passage_ids: list[str] = Field(default_factory=list)
    claimed_entity: str
    claimed_reporting_scope: ReportingScope
    claimed_periods: list[str] = Field(default_factory=list)
    claimed_unit: str | None = None
    claimed_value: Decimal | None = None
    formula_id: Literal["pct_growth_v1"] | None = None
    expected_polarity: SentimentPolarity | None = None

    @field_validator("statement", "claimed_entity")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("field must not be empty")
        return cleaned


class VerificationCheckResult(BaseModel):
    check_name: Literal[
        "eligibility",
        "entity",
        "scope",
        "period",
        "units",
        "numerical_agreement",
        "statement_entailment",
    ]
    passed: bool
    detail: str


class CalculationReceipt(BaseModel):
    receipt_id: str
    formula_id: str
    operand_fact_ids: list[str]
    previous_value: Decimal
    current_value: Decimal
    unit: str
    percentage_change: Decimal


class VerificationDecision(BaseModel):
    """Backend publication decision owned strictly by Verifier."""

    decision_id: str
    claim_id: str
    company_id: str
    status: VerificationStatus
    checks: list[VerificationCheckResult]
    failure_reasons: list[str] = Field(default_factory=list)
    calculation_receipt: CalculationReceipt | None = None
    review_outcome: ReviewOutcome = "confirmed"
    reviewed_by: str | None = None
    review_notes: str | None = None
    decided_at: datetime


class VerificationResponse(BaseModel):
    candidate: CandidateClaim
    claim_id: str
    decision: VerificationDecision
    graph_edges_created: int


class VerifierDecisionListResponse(BaseModel):
    total: int
    supported_count: int
    rejected_count: int
    insufficient_evidence_count: int
    mistaken_acceptances_count: int
    mistaken_rejections_count: int
    decisions: list[VerificationDecision]


class GraphNode(BaseModel):
    node_id: str
    node_type: GraphNodeType
    company_id: str
    label: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    edge_id: str
    from_node_id: str
    edge_type: GraphEdgeType
    to_node_id: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class ClaimGraphResponse(BaseModel):
    claim_id: str
    claim_node: GraphNode
    nodes: list[GraphNode]
    edges: list[GraphEdge]


class AffectedNodesResponse(BaseModel):
    root_node_id: str
    affected_claim_ids: list[str]
    traversed_edges: list[GraphEdge]
