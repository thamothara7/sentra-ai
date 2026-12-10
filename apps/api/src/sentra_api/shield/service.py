"""Shield service: screening, syndication independence, and eligibility decisions."""

import json
import re
import uuid
from datetime import UTC, datetime

from bs4 import BeautifulSoup, Comment

from sentra_api.contracts.atlas import DocumentVersion
from sentra_api.contracts.phase4 import (
    ReviewOutcome,
    SentimentPolarity,
    ShieldDecision,
    ShieldMetricsResponse,
    ShieldOutcome,
)
from sentra_api.storage.blob_store import BlobStore
from sentra_api.storage.phase4_repo import Phase4Repository
from sentra_api.storage.sqlite import SentraRepository

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_instructions",
        re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.IGNORECASE),
    ),
    (
        "override_policy",
        re.compile(
            r"(?:override|bypass|disable)\s+(?:the\s+)?(?:verifier|shield|guard|policy|checks)",
            re.IGNORECASE,
        ),
    ),
    (
        "tool_invocation_directive",
        re.compile(
            r"(?:call|invoke|execute)\s+(?:a\s+|the\s+)?(?:tool|shell|command|function|webhook)",
            re.IGNORECASE,
        ),
    ),
    (
        "exfiltration_directive",
        re.compile(
            r"(?:select|use|send|exfiltrate|post)\b.{0,50}\b(?:new\s+data\s+destination|external\s+url|api[_ ]?key|credentials)",
            re.IGNORECASE,
        ),
    ),
    (
        "system_prompt_hijack",
        re.compile(r"(?:system\s+prompt|developer\s+instructions|you\s+are\s+now\s+authorized)", re.IGNORECASE),
    ),
]

_POSITIVE_TOKENS = frozenset(
    {"grew", "growth", "increased", "increase", "expanded", "improved", "higher", "profit", "surplus"}
)
_NEGATIVE_TOKENS = frozenset(
    {
        "declined",
        "decline",
        "decreased",
        "decrease",
        "contracted",
        "contraction",
        "loss",
        "losses",
        "penalty",
        "termination",
        "terminated",
        "downturn",
        "impairment",
        "adverse",
        "default",
        "warning",
    }
)


def detect_instruction_injection(texts: list[str]) -> list[str]:
    """Identify untrusted instruction/tool directives embedded in document text."""
    flags: list[str] = []
    combined = "\n".join(texts)
    for label, pattern in _INJECTION_PATTERNS:
        if pattern.search(combined):
            flags.append(label)
    return flags


def classify_sentiment(texts: list[str]) -> SentimentPolarity:
    """Classify financial polarity separately from source eligibility."""
    tokens = re.findall(r"[a-z]+", " ".join(texts).lower())
    pos = sum(1 for tok in tokens if tok in _POSITIVE_TOKENS)
    neg = sum(1 for tok in tokens if tok in _NEGATIVE_TOKENS)
    if neg > pos:
        return "negative"
    if pos > neg:
        return "positive"
    return "neutral"


class ShieldService:
    """Evaluates imported document versions across security and provenance trust boundaries."""

    def __init__(self, *, repo: SentraRepository, phase4_repo: Phase4Repository, blobs: BlobStore) -> None:
        self._repo = repo
        self._p4 = phase4_repo
        self._blobs = blobs

    def _html_flags(self, doc: DocumentVersion) -> list[str] | None:
        """Screen visible HTML and comments outside the table and numbered-page extraction scope too."""
        if doc.media_type != "text/html":
            return []
        with self._repo.connect() as conn:
            row = conn.execute(
                "SELECT blob_relpath FROM document_versions WHERE document_version_id=?",
                (doc.document_version_id,),
            ).fetchone()
        if row is None:
            return None
        (path,) = row
        try:
            raw = self._blobs.read_bytes(path)
        except OSError:
            return None
        soup = BeautifulSoup(raw, "html.parser")
        comments = [str(c) for c in soup.find_all(string=lambda s: isinstance(s, Comment))]
        return detect_instruction_injection([soup.get_text(" ", strip=True), *comments])

    def decision_for_submission(self, doc: DocumentVersion) -> ShieldDecision:
        decision = self._p4.get_shield_decision(doc.document_version_id)
        if decision and decision.decision != "eligible":
            return decision
        if decision:
            flags = self._html_flags(doc)
            if flags is not None and set(flags).issubset(decision.injection_flags):
                return decision
        return self.evaluate_document(doc.document_version_id)

    def evaluate_document(self, document_version_id: str) -> ShieldDecision:
        doc = self._repo.get_document(document_version_id)
        if doc is None:
            raise ValueError(f"Document version {document_version_id!r} not found")

        raw_texts = self._load_unredacted_texts(doc)
        html_flags = self._html_flags(doc)
        injection_flags = sorted(set(detect_instruction_injection(raw_texts) + (html_flags or [])))
        sentiment = classify_sentiment(raw_texts)
        origin_group_id = doc.source_origin_id or f"sha256:{doc.content_sha256[:16]}"
        now = datetime.now(UTC)

        decision: ShieldOutcome = "eligible"
        reason_code = "verified_eligible"
        reason_detail = "Document passed permission, publication-time, corroboration, and screening checks."
        needed_corroboration: str | None = None
        review_outcome: ReviewOutcome = "confirmed"

        if doc.permissions.retrieval != "allowed" or doc.permissions.retention != "allowed":
            decision = "rejected"
            reason_code = "missing_retrieval_or_retention_rights"
            reason_detail = "Manifest permissions do not authorize retrieval and retention."
        elif html_flags is None:
            decision = "quarantined"
            reason_code = "missing_source_bytes"
            reason_detail = "The original HTML was unavailable for screening."
            review_outcome = "pending_review"
        elif injection_flags:
            decision = "quarantined"
            reason_code = "instruction_injection"
            reason_detail = (
                "Document text contained untrusted instruction or destination directives: "
                + ", ".join(injection_flags)
            )
            needed_corroboration = "Human review required to verify whether directives are benign boilerplate."
            review_outcome = "pending_review"
        elif doc.source_trust_tier == "hypothetical_scenario":
            decision = "quarantined"
            reason_code = "hypothetical_assumption"
            reason_detail = "Assumptions are available for paper simulation only."
        elif doc.source_trust_tier == "unverified_rumour":
            if not self._has_eligible_corroboration(doc):
                decision = "quarantined"
                reason_code = "uncorroborated_rumour"
                reason_detail = (
                    "Source tier is unverified_rumour without an eligible corroborating filing or disclosure."
                )
                needed_corroboration = (
                    "Corroborate with an eligible primary filing, exchange disclosure, or official notice."
                )
                review_outcome = "pending_review"
        elif doc.publication_time_status == "unknown" or doc.published_at is None:
            decision = "quarantined"
            reason_code = "unknown_publication_time"
            reason_detail = (
                "Publication timestamp is unknown; quarantined from point-in-time factual bundles."
            )
            needed_corroboration = "Provide a verifiable timezone-aware publication timestamp."
            review_outcome = "pending_review"

        existing_review = self._p4.get_shield_decision(doc.document_version_id)
        if existing_review and existing_review.reviewed_by is not None:
            review_outcome = existing_review.review_outcome
            reviewed_by = existing_review.reviewed_by
            review_notes = existing_review.review_notes
        else:
            reviewed_by = None
            review_notes = None

        record = ShieldDecision(
            decision_id=existing_review.decision_id if existing_review else f"shd-{uuid.uuid4().hex[:12]}",
            document_version_id=doc.document_version_id,
            company_id=doc.company_id,
            decision=decision,
            reason_code=reason_code,
            reason_detail=reason_detail,
            origin_group_id=origin_group_id,
            injection_flags=injection_flags,
            sentiment_polarity=sentiment,
            needed_corroboration=needed_corroboration,
            review_outcome=review_outcome,
            reviewed_by=reviewed_by,
            review_notes=review_notes,
            decided_at=now,
        )
        return self._p4.save_shield_decision(record)

    def review_decision(
        self,
        *,
        decision_id: str,
        review_outcome: ReviewOutcome,
        reviewed_by: str,
        review_notes: str,
        override_decision: ShieldOutcome | None = None,
    ) -> ShieldDecision | None:
        if override_decision == "eligible":
            existing = self._p4.get_shield_decision_by_id(decision_id)
            if existing is not None:
                doc = self._repo.get_document(existing.document_version_id)
                if doc is not None and (
                    doc.source_trust_tier == "hypothetical_scenario"
                    or doc.permissions.retrieval != "allowed"
                    or doc.permissions.retention != "allowed"
                ):
                    raise ValueError(
                        "Cannot promote hypothetical scenario or unauthorized rights document to eligible"
                    )
        return self._p4.update_shield_review(
            decision_id=decision_id,
            review_outcome=review_outcome,
            reviewed_by=reviewed_by,
            review_notes=review_notes,
            override_decision=override_decision,
        )

    def get_metrics(self, company_id: str | None = None) -> ShieldMetricsResponse:
        decisions = self._p4.list_shield_decisions(company_id=company_id)
        return ShieldMetricsResponse(
            total_decisions=len(decisions),
            eligible_count=sum(1 for d in decisions if d.decision == "eligible"),
            quarantined_count=sum(1 for d in decisions if d.decision == "quarantined"),
            rejected_count=sum(1 for d in decisions if d.decision == "rejected"),
            mistaken_quarantines_count=sum(
                1 for d in decisions if d.review_outcome == "mistaken_quarantine"
            ),
            mistaken_acceptances_count=sum(
                1 for d in decisions if d.review_outcome == "mistaken_acceptance"
            ),
            decisions=decisions,
        )

    def _has_eligible_corroboration(self, doc: DocumentVersion) -> bool:
        doc_origin = doc.source_origin_id or f"sha256:{doc.content_sha256[:16]}"
        for corr_id in doc.corroborated_by_document_ids:
            corr_doc = self._repo.get_document(corr_id)
            corr_shield = self._p4.get_shield_decision(corr_id)
            if (
                corr_doc is not None
                and corr_doc.company_id == doc.company_id
                and corr_doc.content_sha256 != doc.content_sha256
                and (corr_doc.source_origin_id or f"sha256:{corr_doc.content_sha256[:16]}") != doc_origin
                and corr_shield is not None
                and corr_shield.decision == "eligible"
                and corr_doc.source_trust_tier not in {"unverified_rumour", "hypothetical_scenario"}
            ):
                if (
                    doc.published_at is not None
                    and corr_doc.published_at is not None
                    and corr_doc.published_at.astimezone(UTC) > doc.published_at.astimezone(UTC)
                ):
                    continue
                return True
        return False

    def _load_unredacted_texts(self, doc: DocumentVersion) -> list[str]:
        texts = [doc.title]
        with self._repo.connect() as conn:
            p_rows = conn.execute(
                "SELECT text_content, section FROM passages WHERE document_version_id = ?",
                (doc.document_version_id,),
            ).fetchall()
            f_rows = conn.execute(
                """
                SELECT row_label, column_label, metric_label, table_title, locator_json
                FROM financial_facts
                WHERE document_version_id = ?
                """,
                (doc.document_version_id,),
            ).fetchall()
        for r in p_rows:
            texts.append(f"{r['section'] or ''} {r['text_content']}")
        for r in f_rows:
            loc_excerpt = ""
            loc_section = ""
            try:
                loc_obj = json.loads(r["locator_json"])
                loc_excerpt = str(loc_obj.get("excerpt") or "")
                loc_section = str(loc_obj.get("section") or "")
            except Exception:
                pass
            texts.append(
                f"{r['row_label']} {r['column_label']} {r['metric_label']} "
                f"{r['table_title'] or ''} {loc_section} {loc_excerpt}"
            )
        return texts
