"""Verifier service: validates entity, scope, period, units, math, and entailment."""

import re
import uuid
from datetime import UTC, datetime
from decimal import Decimal

from sentra_api.contracts.atlas import DocumentVersion, FinancialFact, PassageRecord
from sentra_api.contracts.phase4 import (
    CalculationReceipt,
    CandidateClaim,
    GraphEdge,
    GraphNode,
    ReviewOutcome,
    VerificationCheckResult,
    VerificationDecision,
    VerificationResponse,
    VerificationStatus,
    VerifierDecisionListResponse,
)
from sentra_api.contracts.temporal import parse_as_of_cutoff
from sentra_api.shield.fact_policy import fact_is_publishable
from sentra_api.shield.service import classify_sentiment
from sentra_api.storage.phase4_repo import Phase4Repository
from sentra_api.storage.sqlite import SentraRepository

_FY_REF_RE = re.compile(r"\bFY\s*\d{2,4}(?:[-/]\d{2,4})?\b", re.IGNORECASE)
_YEAR_RANGE_RE = re.compile(r"\b20\d{2}[-/]\d{2,4}\b")
_MONTH_NAMES = (
    r"(?:january|jan|february|feb|march|mar|april|apr|may|june|jun|"
    r"july|jul|august|aug|september|sep|sept|october|oct|november|nov|december|dec)"
)
_FULL_DATE_RE = re.compile(
    rf"\b(?:{_MONTH_NAMES}\s+\d{{1,2}},?\s+\d{{4}}|\d{{1,2}}\s+{_MONTH_NAMES},?\s+\d{{4}}|\d{{4}}-\d{{2}}-\d{{2}})\b",
    re.IGNORECASE,
)
_CONTEXT_YEAR_RE = re.compile(
    r"\b(?:in|year|cy|calendar\s+year|ended|as\s+of|for)\s+20\d{2}\b",
    re.IGNORECASE,
)
_LEGAL_ENTITY_SUFFIXES = frozenset({"ltd", "limited", "inc", "corp", "corporation", "plc", "pvt", "private", "co"})
_YEAR_REF_RE = re.compile(r"\b(20\d{2})\b")
_NUM_TOKEN_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
_WORD_RE = re.compile(r"[a-z]{3,}")
_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "from",
        "with",
        "that",
        "this",
        "was",
        "were",
        "are",
        "has",
        "had",
        "into",
        "due",
        "crore",
        "inr",
        "consolidated",
        "standalone",
        "company",
        "limited",
        "year",
        "period",
        "percent",
    }
)
_GROWTH_WORDS = frozenset({"grew", "growth", "increased", "increase", "rose", "expanded", "improved"})
_DECLINE_WORDS = frozenset({"declined", "decline", "decreased", "decrease", "fell", "dropped", "contracted"})


def _normalize_unit_text(unit_str: str) -> tuple[str, str] | None:
    lower = re.sub(r"\s+", " ", unit_str.lower()).strip()
    if "per share" in lower and ("₹" in unit_str or "inr" in lower):
        return "INR", "per_share"
    if "per share" in lower and ("$" in unit_str or "usd" in lower):
        return "USD", "per_share"
    if "per share" in lower and ("€" in unit_str or "eur" in lower):
        return "EUR", "per_share"
    if "per share" in lower and ("£" in unit_str or "gbp" in lower):
        return "GBP", "per_share"
    if lower in {"shares", "number of shares"}:
        return "NONE", "shares"
    if lower in {"%", "percent", "per cent"}:
        return "NONE", "percent"
    if lower in {"times", "×"}:
        return "NONE", "times"
    if ("₹" in unit_str or re.search(r"\b(?:inr|rs\.?)\b", lower)) and "crore" in lower:
        return "INR", "crore"
    if ("₹" in unit_str or re.search(r"\b(?:inr|rs\.?)\b", lower)) and "lakh" in lower:
        return "INR", "lakh"
    if ("₹" in unit_str or re.search(r"\b(?:inr|rs\.?)\b", lower)) and "million" in lower:
        return "INR", "million"
    if ("$" in unit_str or "usd" in lower) and "billion" in lower:
        return "USD", "billion"
    if ("$" in unit_str or "usd" in lower) and "million" in lower:
        return "USD", "million"
    if ("€" in unit_str or "eur" in lower) and "million" in lower:
        return "EUR", "million"
    if ("€" in unit_str or "eur" in lower) and "billion" in lower:
        return "EUR", "billion"
    if ("£" in unit_str or "gbp" in lower) and "million" in lower:
        return "GBP", "million"
    return None


def _extract_statement_numbers(statement: str) -> list[Decimal]:
    cleaned = _FULL_DATE_RE.sub(" ", statement)
    cleaned = _FY_REF_RE.sub(" ", cleaned)
    cleaned = _YEAR_RANGE_RE.sub(" ", cleaned)
    cleaned = _CONTEXT_YEAR_RE.sub(" ", cleaned)
    nums: list[Decimal] = []
    for match in _NUM_TOKEN_RE.findall(cleaned):
        raw = match.replace(",", "")
        val = Decimal(raw)
        if not val.is_finite():
            continue
        nums.append(val)
    return nums


def _fact_period_aliases(fact: FinancialFact) -> set[str]:
    aliases = {fact.period_label.lower()}
    days = (fact.period_end - fact.period_start).days if fact.period_start else None
    if days is None or days >= 300:
        end_yr = str(fact.period_end.year)
        fy_short = f"FY{end_yr[-2:]}"
        aliases.add(end_yr.lower())
        aliases.add(fy_short.lower())
    return aliases


def _statement_fy_tokens(statement: str) -> set[str]:
    tokens: set[str] = set()
    for m in re.findall(r"\bFY\s*(?:20)?(\d{2})(?:[-/]\d{2,4})?\b", statement, re.IGNORECASE):
        tokens.add(f"fy{m}".lower())
    for yr in _YEAR_REF_RE.findall(statement):
        tokens.add(yr.lower())
    return tokens


def _normalize_entity_tokens(name: str) -> tuple[str, ...]:
    tokens = [t for t in re.findall(r"[a-z0-9]+", name.lower()) if t not in _LEGAL_ENTITY_SUFFIXES]
    return tuple(tokens) if tokens else tuple(re.findall(r"[a-z0-9]+", name.lower()))


class VerifierService:
    """Backend gate separating untrusted candidate claims from publication decisions."""

    def __init__(self, *, repo: SentraRepository, phase4_repo: Phase4Repository) -> None:
        self._repo = repo
        self._p4 = phase4_repo

    def verify_claim(self, candidate: CandidateClaim) -> VerificationResponse:
        claim_id = candidate.candidate_id or f"clm-{uuid.uuid4().hex[:12]}"
        cutoff_dt = parse_as_of_cutoff(candidate.as_of)

        cited_facts: list[FinancialFact] = []
        cited_passages: list[PassageRecord] = []
        raw_passages: list[PassageRecord] = []
        docs_by_id: dict[str, DocumentVersion] = {}
        missing_ids: list[str] = []

        for fid in candidate.cited_fact_ids:
            found = self._repo.get_fact_with_document(fid)
            if found is None:
                missing_ids.append(fid)
            else:
                fact, doc = found
                cited_facts.append(fact)
                docs_by_id[doc.document_version_id] = doc

        for pid in candidate.cited_passage_ids:
            p_found = self._p4.get_passage_with_document(pid, redact=True)
            p_raw = self._p4.get_passage_with_document(pid, redact=False)
            if p_found is None or p_raw is None:
                missing_ids.append(pid)
            else:
                passage, doc = p_found
                cited_passages.append(passage)
                raw_passages.append(p_raw[0])
                docs_by_id[doc.document_version_id] = doc

        checks: list[VerificationCheckResult] = []
        failure_reasons: list[str] = []

        # 1. Eligibility & Temporal Availability Check
        elig_ok, elig_detail = self._check_eligibility(
            candidate=candidate,
            cited_facts=cited_facts,
            cited_passages=cited_passages,
            docs=list(docs_by_id.values()),
            missing_ids=missing_ids,
            cutoff=cutoff_dt,
            cutoff_mode=candidate.cutoff_mode,
        )
        checks.append(VerificationCheckResult(check_name="eligibility", passed=elig_ok, detail=elig_detail))
        if not elig_ok:
            failure_reasons.append(elig_detail)

        # 2. Entity Check
        entity_ok, entity_detail = self._check_entity(
            candidate=candidate,
            cited_facts=cited_facts,
            cited_passages=cited_passages,
            docs=list(docs_by_id.values()),
        )
        checks.append(VerificationCheckResult(check_name="entity", passed=entity_ok, detail=entity_detail))
        if not entity_ok:
            failure_reasons.append(entity_detail)

        # 3. Scope Check
        scope_ok, scope_detail = self._check_scope(
            candidate=candidate,
            cited_facts=cited_facts,
            docs=list(docs_by_id.values()),
        )
        checks.append(VerificationCheckResult(check_name="scope", passed=scope_ok, detail=scope_detail))
        if not scope_ok:
            failure_reasons.append(scope_detail)

        # 4. Period Check
        period_ok, period_detail = self._check_period(
            candidate=candidate,
            cited_facts=cited_facts,
            docs=list(docs_by_id.values()),
        )
        checks.append(VerificationCheckResult(check_name="period", passed=period_ok, detail=period_detail))
        if not period_ok:
            failure_reasons.append(period_detail)

        # 5. Units Check
        units_ok, units_detail = self._check_units(
            candidate=candidate,
            cited_facts=cited_facts,
        )
        checks.append(VerificationCheckResult(check_name="units", passed=units_ok, detail=units_detail))
        if not units_ok:
            failure_reasons.append(units_detail)

        # 6. Numerical Agreement Check
        num_ok, num_detail, receipt = self._check_numerical_agreement(
            candidate=candidate,
            cited_facts=cited_facts,
            cited_passages=raw_passages,
        )
        checks.append(
            VerificationCheckResult(check_name="numerical_agreement", passed=num_ok, detail=num_detail)
        )
        if not num_ok:
            failure_reasons.append(num_detail)

        # 7. Statement Entailment Check
        ent_ok, ent_detail = self._check_statement_entailment(
            candidate=candidate,
            cited_facts=cited_facts,
            cited_passages=raw_passages,
            docs=list(docs_by_id.values()),
            receipt=receipt,
        )
        checks.append(
            VerificationCheckResult(check_name="statement_entailment", passed=ent_ok, detail=ent_detail)
        )
        if not ent_ok:
            failure_reasons.append(ent_detail)

        if not candidate.cited_fact_ids and not candidate.cited_passage_ids:
            status: VerificationStatus = "insufficient_evidence"
        elif all(c.passed for c in checks):
            status = "supported"
        else:
            status = "rejected"

        decision_id = f"ver-{uuid.uuid4().hex[:12]}"
        decision = VerificationDecision(
            decision_id=decision_id,
            claim_id=claim_id,
            company_id=candidate.company_id,
            status=status,
            checks=checks,
            failure_reasons=failure_reasons,
            calculation_receipt=receipt,
            decided_at=datetime.now(UTC),
        )

        nodes, edges = self._build_graph(
            candidate=candidate,
            claim_id=claim_id,
            decision=decision,
            cited_facts=cited_facts,
            cited_passages=cited_passages,
            docs=list(docs_by_id.values()),
        )
        edges_created = self._p4.save_verification_and_graph(
            candidate=candidate,
            claim_id=claim_id,
            decision=decision,
            nodes=nodes,
            edges=edges,
        )
        return VerificationResponse(
            candidate=candidate,
            claim_id=claim_id,
            decision=decision,
            graph_edges_created=edges_created,
        )

    def list_decisions(self, company_id: str | None = None) -> VerifierDecisionListResponse:
        decisions = self._p4.list_verification_decisions(company_id=company_id)
        return VerifierDecisionListResponse(
            total=len(decisions),
            supported_count=sum(1 for d in decisions if d.status == "supported"),
            rejected_count=sum(1 for d in decisions if d.status == "rejected"),
            insufficient_evidence_count=sum(
                1 for d in decisions if d.status == "insufficient_evidence"
            ),
            mistaken_acceptances_count=sum(
                1 for d in decisions if d.review_outcome == "mistaken_acceptance"
            ),
            mistaken_rejections_count=sum(
                1 for d in decisions if d.review_outcome == "mistaken_rejection"
            ),
            decisions=decisions,
        )

    def review_decision(
        self,
        *,
        decision_id: str,
        review_outcome: ReviewOutcome,
        reviewed_by: str,
        review_notes: str,
    ) -> VerificationDecision | None:
        return self._p4.update_verifier_review(
            decision_id=decision_id,
            review_outcome=review_outcome,
            reviewed_by=reviewed_by,
            review_notes=review_notes,
        )

    def _check_eligibility(
        self,
        *,
        candidate: CandidateClaim,
        cited_facts: list[FinancialFact],
        cited_passages: list[PassageRecord],
        docs: list[DocumentVersion],
        missing_ids: list[str],
        cutoff: datetime | None,
        cutoff_mode: str,
    ) -> tuple[bool, str]:
        if missing_ids:
            return False, f"Cited evidence IDs not found: {', '.join(missing_ids)}"
        if not cited_facts and not cited_passages:
            return False, "No cited evidence supplied; insufficient evidence for publication."

        cutoff_utc = cutoff.astimezone(UTC) if cutoff else None
        for doc in docs:
            shield = self._p4.get_shield_decision(doc.document_version_id)
            if shield is None or shield.decision != "eligible":
                reason = shield.reason_code if shield else "not_evaluated"
                return (
                    False,
                    f"Cited source {doc.document_version_id} is quarantined/ineligible ({reason}).",
                )
            if doc.publication_time_status == "unknown" or doc.published_at is None:
                return False, f"Cited source {doc.document_version_id} has unknown publication time."
            if cutoff_utc is not None:
                if doc.published_at.astimezone(UTC) > cutoff_utc:
                    return False, f"Cited source {doc.document_version_id} was published after cutoff."
                if cutoff_mode == "replay" and doc.observed_at.astimezone(UTC) > cutoff_utc:
                    return False, f"Cited source {doc.document_version_id} was observed after cutoff."

        documents_by_id = {doc.document_version_id: doc for doc in docs}
        for fact in cited_facts:
            document = documents_by_id[fact.document_version_id]
            if not fact_is_publishable(fact, document):
                return (
                    False,
                    f"Cited fact {fact.fact_id} is an unchecked extracted cell from an external source.",
                )
        if (
            not cited_facts
            and _extract_statement_numbers(candidate.statement)
            and any(
                not doc.is_synthetic
                and doc.source_trust_tier in {"primary_filing", "exchange_disclosure"}
                for doc in docs
            )
        ):
            return (
                False,
                "Numeric corporate claims require checked structured facts, not passages alone.",
            )
        return True, "All cited sources are Shield-eligible and available by the cutoff."

    def _check_entity(
        self,
        *,
        candidate: CandidateClaim,
        cited_facts: list[FinancialFact],
        cited_passages: list[PassageRecord],
        docs: list[DocumentVersion],
    ) -> tuple[bool, str]:
        if not cited_facts and not cited_passages:
            return False, "Cannot verify entity without cited evidence."

        issuer = self._repo.get_company_detail(candidate.company_id)
        allowed_names = {candidate.company_id.lower()}
        if issuer is not None:
            allowed_names.update(
                {
                    issuer.display_name.lower(),
                    issuer.legal_name.lower(),
                }
            )
            if issuer.ticker:
                allowed_names.add(issuer.ticker.lower())

        claimed = candidate.claimed_entity.strip().lower()
        claimed_tokens = _normalize_entity_tokens(claimed)
        allowed_token_sets = {_normalize_entity_tokens(name) for name in allowed_names}
        if not claimed or (claimed not in allowed_names and claimed_tokens not in allowed_token_sets):
            return (
                False,
                f"Claimed entity {candidate.claimed_entity!r} does not match company {candidate.company_id!r}.",
            )

        for fact in cited_facts:
            if fact.company_id != candidate.company_id:
                return (
                    False,
                    f"Entity mismatch: cited fact {fact.fact_id} belongs to {fact.company_id!r}, not {candidate.company_id!r}.",
                )
        for passage in cited_passages:
            if passage.company_id != candidate.company_id:
                return (
                    False,
                    f"Entity mismatch: cited passage {passage.passage_id} belongs to {passage.company_id!r}, not {candidate.company_id!r}.",
                )
        for doc in docs:
            if doc.company_id != candidate.company_id:
                return (
                    False,
                    f"Entity mismatch: cited document {doc.document_version_id} belongs to {doc.company_id!r}.",
                )
        return True, f"Entity verified as {candidate.company_id}."

    @staticmethod
    def _check_scope(
        *,
        candidate: CandidateClaim,
        cited_facts: list[FinancialFact],
        docs: list[DocumentVersion],
    ) -> tuple[bool, str]:
        if not cited_facts and not docs:
            return False, "Cannot verify reporting scope without cited evidence."
        for fact in cited_facts:
            if fact.reporting_scope != candidate.claimed_reporting_scope:
                return (
                    False,
                    f"Scope mismatch: fact {fact.fact_id} is {fact.reporting_scope}, claim asserts {candidate.claimed_reporting_scope}.",
                )
        for doc in docs:
            if doc.reporting_scope != candidate.claimed_reporting_scope:
                return (
                    False,
                    f"Scope mismatch: document {doc.document_version_id} is {doc.reporting_scope}, claim asserts {candidate.claimed_reporting_scope}.",
                )
        return True, f"Reporting scope verified ({candidate.claimed_reporting_scope})."

    @staticmethod
    def _check_period(
        *,
        candidate: CandidateClaim,
        cited_facts: list[FinancialFact],
        docs: list[DocumentVersion],
    ) -> tuple[bool, str]:
        if not cited_facts and not docs:
            return False, "Cannot verify reporting period without cited evidence."

        available_aliases: set[str] = set()
        for fact in cited_facts:
            available_aliases.update(_fact_period_aliases(fact))
        if not cited_facts:
            for doc in docs:
                available_aliases.add(doc.period_label.lower())
                if doc.period_end:
                    available_aliases.add(str(doc.period_end.year))
                    available_aliases.add(f"fy{str(doc.period_end.year)[-2:]}")

        for claimed_period in candidate.claimed_periods:
            if claimed_period.lower() not in available_aliases:
                return (
                    False,
                    f"Period mismatch: claimed period {claimed_period!r} not covered by cited evidence {sorted(available_aliases)}.",
                )

        stmt_periods = _statement_fy_tokens(candidate.statement)
        for token in stmt_periods:
            if token not in available_aliases:
                return (
                    False,
                    f"Wrong-year citation: statement references {token.upper()}, which is absent from cited evidence {sorted(available_aliases)}.",
                )
        return True, "Reporting periods align with cited evidence."

    @staticmethod
    def _check_units(
        *,
        candidate: CandidateClaim,
        cited_facts: list[FinancialFact],
    ) -> tuple[bool, str]:
        if not cited_facts:
            return True, "No structured numeric facts require unit normalization."
        unit_pairs = {(f.currency, f.unit_scale) for f in cited_facts}
        if len(unit_pairs) > 1:
            return False, f"Inconsistent units across cited facts: {sorted(unit_pairs)}."
        currency, scale = next(iter(unit_pairs))
        if currency.upper() == "UNKNOWN" or scale.lower() == "unknown":
            return False, "Cited facts have unknown currency or unit scale."
        if candidate.claimed_unit:
            norm = _normalize_unit_text(candidate.claimed_unit)
            if norm is None or norm != (currency, scale):
                return (
                    False,
                    f"Unit mismatch: cited facts use {currency} {scale}, claim asserts {candidate.claimed_unit!r}.",
                )
        return True, f"Units consistent ({currency} {scale})."

    @staticmethod
    def _check_numerical_agreement(
        *,
        candidate: CandidateClaim,
        cited_facts: list[FinancialFact],
        cited_passages: list[PassageRecord],
    ) -> tuple[bool, str, CalculationReceipt | None]:
        if not cited_facts and not cited_passages:
            return False, "No numeric facts or passages to verify.", None

        if candidate.formula_id == "pct_growth_v1":
            if len(cited_facts) != 2:
                return False, "pct_growth_v1 requires exactly 2 cited facts (previous and current).", None
            ordered = sorted(cited_facts, key=lambda f: f.period_end)
            prev, curr = ordered[0], ordered[1]
            if prev.metric_key != curr.metric_key:
                return False, f"Cannot compare distinct metrics {prev.metric_key} vs {curr.metric_key}.", None
            if prev.period_end >= curr.period_end:
                return False, "Growth operands must have strictly increasing period_end dates.", None
            if prev.period_start and curr.period_start:
                prev_days = (prev.period_end - prev.period_start).days
                curr_days = (curr.period_end - curr.period_start).days
                if abs(prev_days - curr_days) > 10:
                    return (
                        False,
                        f"Period duration mismatch: {prev.period_label} ({prev_days}d) vs {curr.period_label} ({curr_days}d).",
                        None,
                    )
            if prev.value_decimal == Decimal("0"):
                return False, "Growth calculation has a zero denominator.", None

            pct = (((curr.value_decimal - prev.value_decimal) / prev.value_decimal) * Decimal("100")).quantize(
                Decimal("0.01")
            )
            receipt = CalculationReceipt(
                receipt_id=f"rcpt-{uuid.uuid4().hex[:12]}",
                formula_id="pct_growth_v1",
                operand_fact_ids=[prev.fact_id, curr.fact_id],
                previous_value=prev.value_decimal,
                current_value=curr.value_decimal,
                unit=curr.display_unit,
                percentage_change=pct,
            )
            if candidate.claimed_value is not None and abs(pct - candidate.claimed_value) > Decimal("0.1"):
                return (
                    False,
                    f"Numerical mismatch: computed {pct}%, claimed {candidate.claimed_value}%.",
                    receipt,
                )

            allowed_nums = {
                prev.value_decimal,
                curr.value_decimal,
                pct,
                abs(pct),
                pct.quantize(Decimal("1")),
                abs(pct).quantize(Decimal("1")),
            }
            for stmt_num in _extract_statement_numbers(candidate.statement):
                if stmt_num not in allowed_nums:
                    return (
                        False,
                        f"Statement number {stmt_num} does not match cited operands or computed {pct}%.",
                        receipt,
                    )
            return True, f"Deterministic pct_growth_v1 verified ({pct}%).", receipt

        if candidate.claimed_value is not None:
            if not cited_facts:
                return False, "Claimed numeric value requires at least one cited structured fact.", None
            target = cited_facts[0]
            if abs(target.value_decimal - candidate.claimed_value) > Decimal("0.1"):
                return (
                    False,
                    f"Value mismatch: cited fact is {target.value_decimal}, claim asserts {candidate.claimed_value}.",
                    None,
                )
            allowed_fact_nums = {abs(f.value_decimal) for f in cited_facts} | {f.value_decimal for f in cited_facts}
            allowed_fact_nums.update({candidate.claimed_value, abs(candidate.claimed_value)})
            for stmt_num in _extract_statement_numbers(candidate.statement):
                if stmt_num not in allowed_fact_nums and abs(stmt_num) not in allowed_fact_nums:
                    return (
                        False,
                        f"Statement number {stmt_num} disagrees with cited fact value {target.value_decimal}.",
                        None,
                    )
            return True, f"Cited fact value verified ({target.value_decimal}).", None

        # Narrative disclosure check against cited passages/facts
        passage_nums: set[Decimal] = {f.value_decimal for f in cited_facts}
        for p in cited_passages:
            passage_nums.update(_extract_statement_numbers(p.text_content))
            passage_nums.update(abs(n) for n in _extract_statement_numbers(p.text_content))
        for stmt_num in _extract_statement_numbers(candidate.statement):
            if stmt_num not in passage_nums and abs(stmt_num) not in passage_nums:
                return (
                    False,
                    f"Statement number {stmt_num} is unsupported by cited passages or facts.",
                    None,
                )
        return True, "Numeric mentions match cited evidence.", None

    @staticmethod
    def _check_statement_entailment(
        *,
        candidate: CandidateClaim,
        cited_facts: list[FinancialFact],
        cited_passages: list[PassageRecord],
        docs: list[DocumentVersion],
        receipt: CalculationReceipt | None,
    ) -> tuple[bool, str]:
        if not cited_passages and receipt is None and not docs:
            return False, "No cited evidence to support statement entailment."

        if candidate.claim_type == "profitability_assessment":
            profit_metrics = {
                "net_profit",
                "operating_profit",
                "gross_profit",
                "ebitda",
                "total_expenses",
                "gross_margin",
                "operating_margin",
                "net_margin",
            }
            has_profit_fact = any(f.metric_key in profit_metrics for f in cited_facts)
            has_profit_passage = any(
                re.search(r"\b(profit|margin|expense|cost|ebitda|earnings)\b", p.text_content, re.IGNORECASE)
                for p in cited_passages
            )
            if not has_profit_fact and not has_profit_passage:
                return (
                    False,
                    "Profitability claim requires profit, margin, or expense evidence (not revenue alone).",
                )

        stmt_words = set(_WORD_RE.findall(candidate.statement.lower()))
        if receipt is not None:
            if receipt.percentage_change > 0 and (stmt_words & _DECLINE_WORDS):
                return False, "Statement describes a decline despite positive computed growth."
            if receipt.percentage_change < 0 and (stmt_words & _GROWTH_WORDS):
                return False, "Statement describes growth despite negative computed change."

        if cited_passages:
            passage_text = " ".join(p.text_content for p in cited_passages)
            evidence_words = set(_WORD_RE.findall(passage_text.lower())) - _STOPWORDS
            claim_keywords = stmt_words - _STOPWORDS
            overlap = claim_keywords & evidence_words
            if len(overlap) < 2 and receipt is None:
                return (
                    False,
                    "Cited passage does not entail the core terms of the proposed statement.",
                )

            passage_polarity = classify_sentiment([passage_text])
            if passage_polarity == "negative" and (stmt_words & _GROWTH_WORDS) and receipt is None:
                return (
                    False,
                    "Statement asserts positive growth/improvement contradicting negative cited disclosure.",
                )
            if passage_polarity == "positive" and (stmt_words & _DECLINE_WORDS) and receipt is None:
                return (
                    False,
                    "Statement asserts decline contradicting positive cited disclosure.",
                )

        return True, "Statement is entailed by cited evidence."

    @staticmethod
    def _build_graph(
        *,
        candidate: CandidateClaim,
        claim_id: str,
        decision: VerificationDecision,
        cited_facts: list[FinancialFact],
        cited_passages: list[PassageRecord],
        docs: list[DocumentVersion],
    ) -> tuple[list[GraphNode], list[GraphEdge]]:
        nodes: list[GraphNode] = []
        edges: list[GraphEdge] = []

        claim_node_id = f"claim:{claim_id}"
        nodes.append(
            GraphNode(
                node_id=claim_node_id,
                node_type="claim",
                company_id=candidate.company_id,
                label=candidate.statement[:120],
                metadata={"claim_type": candidate.claim_type, "status": decision.status},
            )
        )
        dec_node_id = f"decision:{decision.decision_id}"
        nodes.append(
            GraphNode(
                node_id=dec_node_id,
                node_type="verification_decision",
                company_id=candidate.company_id,
                label=f"{decision.status}",
                metadata={"failure_reasons": decision.failure_reasons},
            )
        )
        edges.append(
            GraphEdge(
                edge_id=f"edge-{uuid.uuid4().hex[:12]}",
                from_node_id=claim_node_id,
                edge_type="VERIFIED_BY",
                to_node_id=dec_node_id,
                metadata={"status": decision.status},
            )
        )

        for doc in docs:
            nodes.append(
                GraphNode(
                    node_id=f"doc:{doc.document_version_id}",
                    node_type="document_version",
                    company_id=doc.company_id,
                    label=doc.title,
                    metadata={"sha256": doc.content_sha256},
                )
            )

        if decision.calculation_receipt is not None:
            rcpt = decision.calculation_receipt
            calc_node_id = f"calc:{rcpt.receipt_id}"
            nodes.append(
                GraphNode(
                    node_id=calc_node_id,
                    node_type="calculation",
                    company_id=candidate.company_id,
                    label=f"{rcpt.formula_id}: {rcpt.percentage_change}%",
                    metadata={"unit": rcpt.unit},
                )
            )
            edges.append(
                GraphEdge(
                    edge_id=f"edge-{uuid.uuid4().hex[:12]}",
                    from_node_id=claim_node_id,
                    edge_type="DERIVED_FROM",
                    to_node_id=calc_node_id,
                )
            )
            for fact in cited_facts:
                fact_node_id = f"fact:{fact.fact_id}"
                nodes.append(
                    GraphNode(
                        node_id=fact_node_id,
                        node_type="fact",
                        company_id=fact.company_id,
                        label=f"{fact.metric_label} {fact.period_label}: {fact.value_decimal} {fact.display_unit}",
                        metadata={"document_version_id": fact.document_version_id},
                    )
                )
                edges.append(
                    GraphEdge(
                        edge_id=f"edge-{uuid.uuid4().hex[:12]}",
                        from_node_id=calc_node_id,
                        edge_type="DERIVED_FROM",
                        to_node_id=fact_node_id,
                    )
                )

        rel_type = "SUPPORTS" if decision.status == "supported" else "CONTRADICTS"
        for fact in cited_facts:
            fact_node_id = f"fact:{fact.fact_id}"
            nodes.append(
                GraphNode(
                    node_id=fact_node_id,
                    node_type="fact",
                    company_id=fact.company_id,
                    label=f"{fact.metric_label} {fact.period_label}: {fact.value_decimal} {fact.display_unit}",
                    metadata={"document_version_id": fact.document_version_id},
                )
            )
            edges.append(
                GraphEdge(
                    edge_id=f"edge-{uuid.uuid4().hex[:12]}",
                    from_node_id=fact_node_id,
                    edge_type="DERIVED_FROM",
                    to_node_id=f"doc:{fact.document_version_id}",
                )
            )
            edges.append(
                GraphEdge(
                    edge_id=f"edge-{uuid.uuid4().hex[:12]}",
                    from_node_id=fact_node_id,
                    edge_type=rel_type,
                    to_node_id=claim_node_id,
                )
            )

        for passage in cited_passages:
            p_node_id = f"passage:{passage.passage_id}"
            nodes.append(
                GraphNode(
                    node_id=p_node_id,
                    node_type="passage",
                    company_id=passage.company_id,
                    label=f"{passage.section} (p.{passage.page_number})",
                    metadata={"document_version_id": passage.document_version_id},
                )
            )
            edges.append(
                GraphEdge(
                    edge_id=f"edge-{uuid.uuid4().hex[:12]}",
                    from_node_id=p_node_id,
                    edge_type="DERIVED_FROM",
                    to_node_id=f"doc:{passage.document_version_id}",
                )
            )
            edges.append(
                GraphEdge(
                    edge_id=f"edge-{uuid.uuid4().hex[:12]}",
                    from_node_id=p_node_id,
                    edge_type=rel_type,
                    to_node_id=claim_node_id,
                )
            )

        return nodes, edges
