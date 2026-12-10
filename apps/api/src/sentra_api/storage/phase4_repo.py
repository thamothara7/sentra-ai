"""SQLite persistence for Shield decisions, Verifier decisions, and the Evidence Graph."""

import json
import sqlite3
from collections import deque
from datetime import UTC, datetime

from sentra_api.contracts.atlas import CutoffMode, DocumentVersion, FinancialFact, PassageRecord
from sentra_api.contracts.phase4 import (
    CalculationReceipt,
    CandidateClaim,
    GraphEdge,
    GraphNode,
    ReviewOutcome,
    ShieldDecision,
    ShieldOutcome,
    VerificationCheckResult,
    VerificationDecision,
)
from sentra_api.storage.sqlite import SentraRepository, _redact_passage


class Phase4Repository:
    """Typed repository for Shield, Lens scoping, Verifier, and Claim Graph tables."""

    def __init__(self, base_repo: SentraRepository) -> None:
        self._repo = base_repo

    def save_shield_decision(self, decision: ShieldDecision) -> ShieldDecision:
        with self._repo.connect() as conn:
            conn.execute(
                """
                INSERT INTO shield_decisions (
                    decision_id, document_version_id, company_id, decision,
                    reason_code, reason_detail, origin_group_id,
                    injection_flags_json, sentiment_polarity, needed_corroboration,
                    review_outcome, reviewed_by, review_notes, decided_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(document_version_id) DO UPDATE SET
                    decision_id = excluded.decision_id,
                    decision = excluded.decision,
                    reason_code = excluded.reason_code,
                    reason_detail = excluded.reason_detail,
                    origin_group_id = excluded.origin_group_id,
                    injection_flags_json = excluded.injection_flags_json,
                    sentiment_polarity = excluded.sentiment_polarity,
                    needed_corroboration = excluded.needed_corroboration,
                    review_outcome = excluded.review_outcome,
                    reviewed_by = excluded.reviewed_by,
                    review_notes = excluded.review_notes,
                    decided_at = excluded.decided_at
                """,
                (
                    decision.decision_id,
                    decision.document_version_id,
                    decision.company_id,
                    decision.decision,
                    decision.reason_code,
                    decision.reason_detail,
                    decision.origin_group_id,
                    json.dumps(decision.injection_flags),
                    decision.sentiment_polarity,
                    decision.needed_corroboration,
                    decision.review_outcome,
                    decision.reviewed_by,
                    decision.review_notes,
                    decision.decided_at.astimezone(UTC).isoformat(),
                ),
            )
        return decision

    def get_shield_decision(self, document_version_id: str) -> ShieldDecision | None:
        with self._repo.connect() as conn:
            row = conn.execute(
                "SELECT * FROM shield_decisions WHERE document_version_id = ?",
                (document_version_id,),
            ).fetchone()
            return self._row_to_shield(row) if row else None

    def get_shield_decision_by_id(self, decision_id: str) -> ShieldDecision | None:
        with self._repo.connect() as conn:
            row = conn.execute(
                "SELECT * FROM shield_decisions WHERE decision_id = ?",
                (decision_id,),
            ).fetchone()
            return self._row_to_shield(row) if row else None

    def list_shield_decisions(
        self,
        *,
        company_id: str | None = None,
        decision: ShieldOutcome | None = None,
        review_outcome: ReviewOutcome | None = None,
    ) -> list[ShieldDecision]:
        clauses: list[str] = []
        params: list[str] = []
        if company_id:
            clauses.append("company_id = ?")
            params.append(company_id)
        if decision:
            clauses.append("decision = ?")
            params.append(decision)
        if review_outcome:
            clauses.append("review_outcome = ?")
            params.append(review_outcome)
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._repo.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM shield_decisions {where_sql} ORDER BY decided_at DESC",
                params,
            ).fetchall()
            return [self._row_to_shield(r) for r in rows]

    def update_shield_review(
        self,
        *,
        decision_id: str,
        review_outcome: ReviewOutcome,
        reviewed_by: str,
        review_notes: str,
        override_decision: ShieldOutcome | None = None,
    ) -> ShieldDecision | None:
        with self._repo.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM shield_decisions WHERE decision_id = ?",
                (decision_id,),
            ).fetchone()
            if existing is None:
                return None
            new_decision = override_decision or existing["decision"]
            conn.execute(
                """
                UPDATE shield_decisions
                SET decision = ?, review_outcome = ?, reviewed_by = ?, review_notes = ?
                WHERE decision_id = ?
                """,
                (new_decision, review_outcome, reviewed_by, review_notes, decision_id),
            )
            updated = conn.execute(
                "SELECT * FROM shield_decisions WHERE decision_id = ?",
                (decision_id,),
            ).fetchone()
            assert updated is not None
            return self._row_to_shield(updated)

    def list_scoped_eligible_documents(
        self,
        *,
        company_id: str,
        cutoff: datetime | None,
        cutoff_mode: CutoffMode,
        reporting_scope: str | None = None,
    ) -> tuple[
        list[DocumentVersion],
        dict[str, ShieldDecision],
        list[tuple[DocumentVersion, ShieldDecision | None, str]],
        int,
        int,
    ]:
        """Scope strictly by issuer, Shield eligibility, and cutoff BEFORE lexical ranking."""
        clauses = ["company_id = ?"]
        params: list[str] = [company_id]
        if reporting_scope:
            clauses.append("reporting_scope = ?")
            params.append(reporting_scope)
        where_sql = " AND ".join(clauses)

        with self._repo.connect() as conn:
            doc_rows = conn.execute(
                f"SELECT * FROM document_versions WHERE {where_sql} ORDER BY created_at DESC",
                params,
            ).fetchall()
            shield_rows = conn.execute(
                "SELECT * FROM shield_decisions WHERE company_id = ?",
                (company_id,),
            ).fetchall()
            shield_by_doc = {
                str(r["document_version_id"]): self._row_to_shield(r) for r in shield_rows
            }

        cutoff_utc = cutoff.astimezone(UTC) if cutoff else None
        eligible_docs: list[DocumentVersion] = []
        excluded_quarantined: list[tuple[DocumentVersion, ShieldDecision | None, str]] = []
        excluded_cutoff = 0
        excluded_unknown_pub = 0

        for row in doc_rows:
            doc = self._repo._row_to_document(row)
            shield = shield_by_doc.get(doc.document_version_id)

            if doc.publication_time_status == "unknown" or doc.published_at is None:
                excluded_unknown_pub += 1
                if shield and shield.decision != "eligible":
                    excluded_quarantined.append((doc, shield, shield.reason_detail))
                continue

            if cutoff_utc is not None:
                if doc.published_at.astimezone(UTC) > cutoff_utc:
                    excluded_cutoff += 1
                    continue
                if cutoff_mode == "replay" and doc.observed_at.astimezone(UTC) > cutoff_utc:
                    excluded_cutoff += 1
                    continue

            if shield is None:
                excluded_quarantined.append((doc, None, "Document has not been evaluated by Shield"))
                continue

            if shield.decision != "eligible":
                excluded_quarantined.append((doc, shield, shield.reason_detail))
                continue

            eligible_docs.append(doc)

        return (
            eligible_docs,
            shield_by_doc,
            excluded_quarantined,
            excluded_cutoff,
            excluded_unknown_pub,
        )

    def get_passage_with_document(
        self, passage_id: str, *, redact: bool = True
    ) -> tuple[PassageRecord, DocumentVersion] | None:
        with self._repo.connect() as conn:
            p_row = conn.execute(
                "SELECT * FROM passages WHERE passage_id = ?",
                (passage_id,),
            ).fetchone()
            if p_row is None:
                return None
            d_row = conn.execute(
                "SELECT * FROM document_versions WHERE document_version_id = ?",
                (p_row["document_version_id"],),
            ).fetchone()
            if d_row is None:
                return None
            doc = self._repo._row_to_document(d_row)
            raw_passage = self._repo._row_to_passage(p_row)
            passage = _redact_passage(raw_passage, doc.permissions) if redact else raw_passage
            return passage, doc

    def save_verification_and_graph(
        self,
        *,
        candidate: CandidateClaim,
        claim_id: str,
        decision: VerificationDecision,
        nodes: list[GraphNode],
        edges: list[GraphEdge],
    ) -> int:
        now_iso = datetime.now(UTC).isoformat()
        with self._repo.connect() as conn:
            conn.execute(
                """
                INSERT INTO candidate_claims (
                    claim_id, company_id, claim_type, statement, candidate_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(claim_id) DO UPDATE SET
                    statement = excluded.statement,
                    candidate_json = excluded.candidate_json
                """,
                (
                    claim_id,
                    candidate.company_id,
                    candidate.claim_type,
                    candidate.statement,
                    candidate.model_dump_json(),
                    now_iso,
                ),
            )
            conn.execute(
                """
                INSERT INTO verification_decisions (
                    decision_id, claim_id, company_id, status, checks_json,
                    failure_reasons_json, calculation_receipt_json,
                    review_outcome, reviewed_by, review_notes, decided_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    decision.decision_id,
                    claim_id,
                    decision.company_id,
                    decision.status,
                    json.dumps([c.model_dump(mode="json") for c in decision.checks]),
                    json.dumps(decision.failure_reasons),
                    (
                        decision.calculation_receipt.model_dump_json()
                        if decision.calculation_receipt
                        else None
                    ),
                    decision.review_outcome,
                    decision.reviewed_by,
                    decision.review_notes,
                    decision.decided_at.astimezone(UTC).isoformat(),
                ),
            )
            for node in nodes:
                conn.execute(
                    """
                    INSERT INTO graph_nodes (
                        node_id, node_type, company_id, label, metadata_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(node_id) DO UPDATE SET
                        label = excluded.label,
                        metadata_json = excluded.metadata_json
                    """,
                    (
                        node.node_id,
                        node.node_type,
                        node.company_id,
                        node.label,
                        json.dumps(node.metadata),
                        now_iso,
                    ),
                )
            edges_inserted = 0
            for edge in edges:
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO graph_edges (
                        edge_id, from_node_id, edge_type, to_node_id, metadata_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        edge.edge_id,
                        edge.from_node_id,
                        edge.edge_type,
                        edge.to_node_id,
                        json.dumps(edge.metadata),
                        now_iso,
                    ),
                )
                edges_inserted += cur.rowcount
            return edges_inserted

    def list_verification_decisions(
        self, company_id: str | None = None
    ) -> list[VerificationDecision]:
        with self._repo.connect() as conn:
            if company_id:
                rows = conn.execute(
                    "SELECT * FROM verification_decisions WHERE company_id = ? ORDER BY decided_at DESC",
                    (company_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM verification_decisions ORDER BY decided_at DESC"
                ).fetchall()
            return [self._row_to_verification(r) for r in rows]

    def update_verifier_review(
        self,
        *,
        decision_id: str,
        review_outcome: ReviewOutcome,
        reviewed_by: str,
        review_notes: str,
    ) -> VerificationDecision | None:
        with self._repo.connect() as conn:
            existing = conn.execute(
                "SELECT * FROM verification_decisions WHERE decision_id = ?",
                (decision_id,),
            ).fetchone()
            if existing is None:
                return None
            conn.execute(
                """
                UPDATE verification_decisions
                SET review_outcome = ?, reviewed_by = ?, review_notes = ?
                WHERE decision_id = ?
                """,
                (review_outcome, reviewed_by, review_notes, decision_id),
            )
            updated = conn.execute(
                "SELECT * FROM verification_decisions WHERE decision_id = ?",
                (decision_id,),
            ).fetchone()
            assert updated is not None
            return self._row_to_verification(updated)

    def get_claim_graph(
        self, claim_id: str
    ) -> tuple[GraphNode, list[GraphNode], list[GraphEdge]] | None:
        claim_node_id = f"claim:{claim_id}"
        with self._repo.connect() as conn:
            root_row = conn.execute(
                "SELECT * FROM graph_nodes WHERE node_id = ?",
                (claim_node_id,),
            ).fetchone()
            if root_row is None:
                return None
            claim_node = self._row_to_node(root_row)

            visited_nodes: dict[str, GraphNode] = {claim_node_id: claim_node}
            edges_map: dict[str, GraphEdge] = {}
            queue: deque[str] = deque([claim_node_id])

            while queue:
                current = queue.popleft()
                e_rows = conn.execute(
                    """
                    SELECT * FROM graph_edges
                    WHERE from_node_id = ? OR to_node_id = ?
                    ORDER BY created_at ASC
                    """,
                    (current, current),
                ).fetchall()
                for e_row in e_rows:
                    edge = self._row_to_edge(e_row)
                    edges_map[edge.edge_id] = edge
                    for neighbor_id in (edge.from_node_id, edge.to_node_id):
                        if neighbor_id not in visited_nodes:
                            n_row = conn.execute(
                                "SELECT * FROM graph_nodes WHERE node_id = ?",
                                (neighbor_id,),
                            ).fetchone()
                            if n_row is not None:
                                visited_nodes[neighbor_id] = self._row_to_node(n_row)
                                queue.append(neighbor_id)

            return claim_node, list(visited_nodes.values()), list(edges_map.values())

    def find_affected_claims(self, root_node_id: str) -> tuple[list[str], list[GraphEdge]]:
        """Traverse directed graph edges backward and forward from a changed fact/doc/calc."""
        with self._repo.connect() as conn:
            visited: set[str] = {root_node_id}
            queue: deque[str] = deque([root_node_id])
            traversed: list[GraphEdge] = []
            seen_edges: set[str] = set()
            affected_claims: set[str] = set()

            while queue:
                current = queue.popleft()
                rows = conn.execute(
                    """
                    SELECT * FROM graph_edges
                    WHERE to_node_id = ? OR (from_node_id = ? AND edge_type IN ('SUPPORTS', 'CONTRADICTS', 'QUALIFIES', 'SUPERSEDES'))
                    """,
                    (current, current),
                ).fetchall()
                for r in rows:
                    edge = self._row_to_edge(r)
                    if edge.edge_id not in seen_edges:
                        seen_edges.add(edge.edge_id)
                        traversed.append(edge)
                    next_id = edge.from_node_id if edge.to_node_id == current else edge.to_node_id
                    if next_id.startswith("claim:"):
                        affected_claims.add(next_id.removeprefix("claim:"))
                    if next_id not in visited:
                        visited.add(next_id)
                        queue.append(next_id)

            return sorted(affected_claims), traversed

    def add_supersedes_edge(
        self,
        *,
        company_id: str,
        new_fact: FinancialFact,
        old_fact: FinancialFact,
        reason: str = "Verified filing amendment superseded prior fact value.",
    ) -> GraphEdge:
        """Persist a directed SUPERSEDES edge between a replacement fact and the earlier fact."""
        now_iso = datetime.now(UTC).isoformat()
        new_node_id = f"fact:{new_fact.fact_id}"
        old_node_id = f"fact:{old_fact.fact_id}"
        edge = GraphEdge(
            edge_id=f"edge-sup-{new_fact.fact_id[:12]}-{old_fact.fact_id[:12]}",
            from_node_id=new_node_id,
            edge_type="SUPERSEDES",
            to_node_id=old_node_id,
            metadata={
                "reason": reason,
                "previous_value": str(old_fact.value_decimal),
                "replacement_value": str(new_fact.value_decimal),
            },
        )
        with self._repo.connect() as conn:
            for fact, node_id in ((new_fact, new_node_id), (old_fact, old_node_id)):
                conn.execute(
                    """
                    INSERT INTO graph_nodes (
                        node_id, node_type, company_id, label, metadata_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(node_id) DO NOTHING
                    """,
                    (
                        node_id,
                        "fact",
                        company_id,
                        f"{fact.metric_label} {fact.period_label}: {fact.value_decimal} {fact.display_unit}",
                        json.dumps({"document_version_id": fact.document_version_id}),
                        now_iso,
                    ),
                )
            conn.execute(
                """
                INSERT OR IGNORE INTO graph_edges (
                    edge_id, from_node_id, edge_type, to_node_id, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    edge.edge_id,
                    edge.from_node_id,
                    edge.edge_type,
                    edge.to_node_id,
                    json.dumps(edge.metadata),
                    now_iso,
                ),
            )
        return edge

    @staticmethod
    def _row_to_shield(row: sqlite3.Row) -> ShieldDecision:
        return ShieldDecision(
            decision_id=row["decision_id"],
            document_version_id=row["document_version_id"],
            company_id=row["company_id"],
            decision=row["decision"],
            reason_code=row["reason_code"],
            reason_detail=row["reason_detail"],
            origin_group_id=row["origin_group_id"],
            injection_flags=json.loads(row["injection_flags_json"]),
            sentiment_polarity=row["sentiment_polarity"],
            needed_corroboration=row["needed_corroboration"],
            review_outcome=row["review_outcome"],
            reviewed_by=row["reviewed_by"],
            review_notes=row["review_notes"],
            decided_at=datetime.fromisoformat(row["decided_at"]),
        )

    @staticmethod
    def _row_to_verification(row: sqlite3.Row) -> VerificationDecision:
        checks = [
            VerificationCheckResult.model_validate(item)
            for item in json.loads(row["checks_json"])
        ]
        receipt = (
            CalculationReceipt.model_validate_json(row["calculation_receipt_json"])
            if row["calculation_receipt_json"]
            else None
        )
        return VerificationDecision(
            decision_id=row["decision_id"],
            claim_id=row["claim_id"],
            company_id=row["company_id"],
            status=row["status"],
            checks=checks,
            failure_reasons=json.loads(row["failure_reasons_json"]),
            calculation_receipt=receipt,
            review_outcome=row["review_outcome"],
            reviewed_by=row["reviewed_by"],
            review_notes=row["review_notes"],
            decided_at=datetime.fromisoformat(row["decided_at"]),
        )

    @staticmethod
    def _row_to_node(row: sqlite3.Row) -> GraphNode:
        return GraphNode(
            node_id=row["node_id"],
            node_type=row["node_type"],
            company_id=row["company_id"],
            label=row["label"],
            metadata=json.loads(row["metadata_json"]),
        )

    @staticmethod
    def _row_to_edge(row: sqlite3.Row) -> GraphEdge:
        return GraphEdge(
            edge_id=row["edge_id"],
            from_node_id=row["from_node_id"],
            edge_type=row["edge_type"],
            to_node_id=row["to_node_id"],
            metadata=json.loads(row["metadata_json"]),
        )
