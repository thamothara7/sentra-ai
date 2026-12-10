"""Lens service: scoped Okapi BM25 lexical baseline and structured fact retrieval."""

import math
import re
import uuid
from collections import Counter
from datetime import UTC, datetime

from sentra_api.contracts.atlas import FinancialFact, PassageRecord
from sentra_api.contracts.phase4 import (
    EvidenceBundle,
    ExcludedDocumentNotice,
    LensQueryRequest,
    RankedPassage,
)
from sentra_api.contracts.temporal import parse_as_of_cutoff
from sentra_api.shield.fact_policy import fact_is_publishable
from sentra_api.storage.phase4_repo import Phase4Repository
from sentra_api.storage.sqlite import SentraRepository

_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "by",
        "did",
        "for",
        "from",
        "how",
        "in",
        "is",
        "of",
        "on",
        "or",
        "the",
        "to",
        "was",
        "were",
        "what",
        "which",
    }
)


def _tokenize(text: str) -> list[str]:
    return [tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in _STOPWORDS]


def _score_okapi_bm25(
    *,
    query_tokens: list[str],
    passages: list[PassageRecord],
    k1: float = 1.5,
    b: float = 0.75,
) -> list[tuple[PassageRecord, float]]:
    """Compute BM25 strictly over pre-scoped passages (zero post-cutoff IDF leakage)."""
    if not passages or not query_tokens:
        return []

    doc_tokens = [_tokenize(f"{p.section} {p.text_content}") for p in passages]
    n_docs = len(doc_tokens)
    avg_dl = sum(len(toks) for toks in doc_tokens) / max(1, n_docs)

    df: Counter[str] = Counter()
    for toks in doc_tokens:
        for term in set(toks):
            df[term] += 1

    unique_q = list(dict.fromkeys(query_tokens))
    scored: list[tuple[PassageRecord, float]] = []
    for passage, toks in zip(passages, doc_tokens, strict=True):
        if not toks:
            continue
        tf = Counter(toks)
        dl = len(toks)
        score = 0.0
        for term in unique_q:
            freq = tf.get(term, 0)
            if freq == 0:
                continue
            n_q = df.get(term, 0)
            idf = math.log(((n_docs - n_q + 0.5) / (n_q + 0.5)) + 1.0)
            denom = freq + k1 * (1.0 - b + b * (dl / avg_dl))
            score += idf * ((freq * (k1 + 1.0)) / denom)
        if score > 0.0:
            scored.append((passage, round(score, 6)))

    scored.sort(
        key=lambda item: (
            -item[1],
            item[0].page_number,
            item[0].paragraph_index,
            item[0].passage_id,
        )
    )
    return scored


class LensService:
    """Builds immutable, issuer- and cutoff-scoped evidence bundles before ranking."""

    def __init__(self, *, repo: SentraRepository, phase4_repo: Phase4Repository) -> None:
        self._repo = repo
        self._p4 = phase4_repo

    def retrieve_bundle(self, request: LensQueryRequest) -> EvidenceBundle:
        cutoff_dt = parse_as_of_cutoff(request.as_of)
        (
            eligible_docs,
            shield_by_doc,
            excluded_quarantined_tuples,
            excluded_cutoff,
            excluded_unknown_pub,
        ) = self._p4.list_scoped_eligible_documents(
            company_id=request.company_id,
            cutoff=cutoff_dt,
            cutoff_mode=request.cutoff_mode,
            reporting_scope=request.reporting_scope,
        )

        facts: list[FinancialFact] = []
        scoped_passages: list[PassageRecord] = []
        origin_groups: set[str] = set()

        for doc in eligible_docs:
            shield = shield_by_doc[doc.document_version_id]
            origin_groups.add(shield.origin_group_id)
            doc_facts = [
                fact
                for fact in self._repo.list_facts_for_document(doc.document_version_id)
                if fact_is_publishable(fact, doc)
            ]
            if request.metric_key:
                doc_facts = [f for f in doc_facts if f.metric_key == request.metric_key]
            facts.extend(doc_facts)
            scoped_passages.extend(self._repo.list_passages_for_document(doc.document_version_id))

        doc_rank = {
            doc.document_version_id: (
                (doc.published_at or doc.created_at).astimezone(UTC),
                doc.version_number,
                doc.observed_at.astimezone(UTC),
            )
            for doc in eligible_docs
        }
        facts.sort(
            key=lambda f: (
                f.period_end,
                doc_rank.get(f.document_version_id, (datetime.min.replace(tzinfo=UTC), 0, datetime.min.replace(tzinfo=UTC))),
                f.locator.page,
                f.locator.table,
                f.fact_id,
            )
        )

        query_tokens = _tokenize(request.question)
        ranked_raw = _score_okapi_bm25(
            query_tokens=query_tokens,
            passages=scoped_passages,
        )[: request.limit]
        if not ranked_raw and not query_tokens and not facts and scoped_passages:
            ordered_p = sorted(
                scoped_passages,
                key=lambda p: (p.page_number, p.paragraph_index, p.passage_id),
            )[: request.limit]
            ranked_raw = [(p, 0.0) for p in ordered_p]

        ranked_passages = [
            RankedPassage(
                passage=passage,
                document_version_id=passage.document_version_id,
                bm25_score=score,
                rank=idx + 1,
                origin_group_id=shield_by_doc[passage.document_version_id].origin_group_id,
            )
            for idx, (passage, score) in enumerate(ranked_raw)
        ]

        excluded_notices = [
            ExcludedDocumentNotice(
                document_version_id=doc.document_version_id,
                title=doc.title,
                exclusion_reason=reason,
                shield_decision=sh.decision if sh else None,
                reason_code=sh.reason_code if sh else None,
            )
            for doc, sh, reason in excluded_quarantined_tuples
        ]

        return EvidenceBundle(
            bundle_id=f"bnd-{uuid.uuid4().hex[:12]}",
            company_id=request.company_id,
            question=request.question,
            as_of=request.as_of,
            cutoff_mode=request.cutoff_mode,
            eligible_documents=eligible_docs,
            raw_sources_count=len(eligible_docs),
            independent_origin_count=len(origin_groups),
            facts=facts,
            ranked_passages=ranked_passages,
            excluded_quarantined=excluded_notices,
            excluded_cutoff_count=excluded_cutoff,
            excluded_unknown_publication_count=excluded_unknown_pub,
            created_at=datetime.now(UTC),
        )
