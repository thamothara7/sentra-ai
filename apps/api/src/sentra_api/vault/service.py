"""Versioned factual snapshots derived from published research and screened Atlas records."""

import json
import sqlite3
import uuid
from datetime import UTC, datetime
from time import perf_counter

from sentra_api.atlas.service import AtlasImportService
from sentra_api.contracts.atlas import (
    CutoffMode,
    DocumentVersion,
    FinancialFact,
    IssuerInput,
    PermissionMatrix,
    SourceManifest,
)
from sentra_api.contracts.phase5 import ResearchReportRecord, VerifiedReportClaim
from sentra_api.contracts.phase7 import (
    ShockEvent,
    ShockSubmission,
    VaultCompareClaimChange,
    VaultCompareResponse,
    VaultReportSummary,
    VaultSnapshot,
)
from sentra_api.contracts.temporal import parse_as_of_cutoff
from sentra_api.quant.service import compute_revenue_growth
from sentra_api.risk.service import RiskService
from sentra_api.shield.service import ShieldService
from sentra_api.storage.phase4_repo import Phase4Repository
from sentra_api.storage.phase5_repo import Phase5Repository
from sentra_api.storage.sqlite import IdempotencyConflictError, SentraRepository
from sentra_api.verifier.service import VerifierService


class VaultNotFound(Exception):
    pass


def period_key(fact: FinancialFact) -> tuple[object, ...]:
    return (
        fact.company_id,
        fact.reporting_scope,
        fact.metric_key,
        fact.period_start,
        fact.period_end,
        fact.currency,
        fact.unit_scale,
    )


def available_at(doc: DocumentVersion, cutoff: datetime, mode: CutoffMode) -> bool:
    return (
        doc.published_at is not None
        and doc.published_at <= cutoff
        and (mode == "public" or doc.observed_at <= cutoff)
    )


class VaultService:
    def __init__(
        self,
        repo: SentraRepository,
        graph: Phase4Repository,
        reports: Phase5Repository,
        verifier: VerifierService,
        risk: RiskService,
        atlas: AtlasImportService,
        shield: ShieldService,
    ) -> None:
        self.repo = repo
        self.graph = graph
        self.reports = reports
        self.verifier = verifier
        self.risk = risk
        self.atlas = atlas
        self.shield = shield

    def _root(self, report_id: str) -> ResearchReportRecord:
        root = self.reports.get_report(report_id)
        if root is None:
            raise VaultNotFound("Published report not found")
        return root

    def list_reports(self) -> list[VaultReportSummary]:
        with self.repo.connect() as conn:
            rows = conn.execute(
                """
                SELECT report_json FROM research_reports
                ORDER BY published_at DESC
                """
            ).fetchall()
            summaries: list[VaultReportSummary] = []
            for row in rows:
                report = ResearchReportRecord.model_validate_json(row[0])
                rev_row = conn.execute(
                    "SELECT COUNT(*), COALESCE(MAX(version), 1) FROM vault_revisions WHERE report_id = ?",
                    (report.report_id,),
                ).fetchone()
                rev_count = int(rev_row[0]) if rev_row else 0
                max_ver = max(1, int(rev_row[1]) if rev_row else 1)
                summaries.append(
                    VaultReportSummary(
                        report_id=report.report_id,
                        run_id=report.run_id,
                        company_id=report.company_id,
                        question=report.question,
                        data_mode=report.data_mode,
                        latest_version=max_ver,
                        versions_count=1 + rev_count,
                        as_of=report.source_snapshot.as_of,
                        published_at=report.published_at,
                    )
                )
            return summaries

    def versions(self, report_id: str) -> list[VaultSnapshot]:
        root = self._root(report_id)
        with self.repo.connect() as conn:
            rows = conn.execute(
                "SELECT snapshot_json FROM vault_revisions WHERE report_id=? ORDER BY version",
                (report_id,),
            )
            return [
                VaultSnapshot.original(root),
                *(VaultSnapshot.model_validate_json(row[0]) for row in rows),
            ]

    def events(self, report_id: str) -> list[ShockEvent]:
        self._root(report_id)
        with self.repo.connect() as conn:
            rows = conn.execute(
                "SELECT event_json FROM shock_events WHERE report_id=? ORDER BY rowid", (report_id,)
            )
            return [ShockEvent.model_validate_json(row[0]) for row in rows]

    def event_detail(self, report_id: str, event_id: str) -> ShockEvent:
        self._root(report_id)
        with self.repo.connect() as conn:
            row = conn.execute(
                "SELECT event_json FROM shock_events WHERE report_id=? AND event_id=?",
                (report_id, event_id),
            ).fetchone()
            if row is None:
                raise VaultNotFound(f"Shock event {event_id!r} not found for report {report_id!r}")
            return ShockEvent.model_validate_json(row[0])

    def compare_versions(
        self,
        report_id: str,
        *,
        from_version: int = 1,
        to_version: int = 2,
    ) -> VaultCompareResponse:
        root = self._root(report_id)
        snaps = self.versions(report_id)
        by_ver = {s.version: s for s in snaps}
        evts = self.events(report_id)
        left = by_ver.get(from_version)
        right = by_ver.get(to_version)

        initiating_event = next(
            (e for e in evts if e.new_version == to_version and e.outcome == "revised"),
            None,
        )

        unavailable_reason: str | None = None
        if len(snaps) < 2:
            unavailable_reason = (
                "A second report version is required for comparison; submit an accepted correction in ShockLab."
            )
        elif left is None and right is None:
            unavailable_reason = f"Neither version v{from_version} nor v{to_version} exists for report {report_id}."
        elif left is None:
            unavailable_reason = f"Version v{from_version} is unavailable; keeping v{to_version} inspectable."
        elif right is None:
            unavailable_reason = f"Version v{to_version} is unavailable; keeping v{from_version} inspectable."

        changes: list[VaultCompareClaimChange] = []
        if left is not None and right is not None:
            left_map = {c.candidate.claim_type: c for c in left.accepted_claims}
            right_map = {c.candidate.claim_type: c for c in right.accepted_claims}
            ordered_keys = list(dict.fromkeys([*left_map.keys(), *right_map.keys()]))
            for key in ordered_keys:
                lc = left_map.get(key)
                rc = right_map.get(key)
                if lc is None and rc is not None:
                    changes.append(
                        VaultCompareClaimChange(
                            claim_key=key,
                            status="added",
                            current_claim_id=rc.claim_id,
                            current_statement=rc.candidate.statement,
                            current_value=rc.candidate.claimed_value,
                            unit=rc.candidate.claimed_unit,
                        )
                    )
                elif lc is not None and rc is None:
                    changes.append(
                        VaultCompareClaimChange(
                            claim_key=key,
                            status="withdrawn",
                            previous_claim_id=lc.claim_id,
                            previous_statement=lc.candidate.statement,
                            previous_value=lc.candidate.claimed_value,
                            unit=lc.candidate.claimed_unit,
                        )
                    )
                elif lc is not None and rc is not None:
                    prev_val = lc.candidate.claimed_value
                    curr_val = rc.candidate.claimed_value
                    same = (
                        lc.candidate.statement == rc.candidate.statement
                        and prev_val == curr_val
                    )
                    diff_pts = (
                        curr_val - prev_val
                        if prev_val is not None
                        and curr_val is not None
                        and (lc.candidate.formula_id == "pct_growth_v1" or rc.candidate.formula_id == "pct_growth_v1")
                        else None
                    )
                    changes.append(
                        VaultCompareClaimChange(
                            claim_key=key,
                            status="unchanged" if same else "changed",
                            previous_claim_id=lc.claim_id,
                            current_claim_id=rc.claim_id,
                            previous_statement=lc.candidate.statement,
                            current_statement=rc.candidate.statement,
                            previous_value=prev_val,
                            current_value=curr_val,
                            unit=rc.candidate.claimed_unit or lc.candidate.claimed_unit,
                            change_percentage_points=diff_pts,
                        )
                    )

        return VaultCompareResponse(
            report_id=report_id,
            company_id=root.company_id,
            question=root.question,
            data_mode=root.data_mode,
            from_version=from_version,
            to_version=to_version,
            available_versions=snaps,
            left_snapshot=left,
            right_snapshot=right,
            initiating_event=initiating_event,
            changed_claims=changes,
            unavailable_reason=unavailable_reason,
        )

    def submit(self, report_id: str, req: ShockSubmission) -> ShockEvent:
        started = perf_counter()
        cutoff = parse_as_of_cutoff(req.as_of)
        assert cutoff is not None
        payload = json.dumps(req.model_dump(mode="json"), sort_keys=True)
        with self.repo.write_transaction() as conn:
            existing = conn.execute(
                "SELECT request_json,event_json FROM shock_events WHERE report_id=? AND idempotency_key=?",
                (report_id, req.idempotency_key),
            ).fetchone()
            if existing:
                if existing[0] != payload:
                    raise IdempotencyConflictError(
                        "Submission key already belongs to a different event"
                    )
                return ShockEvent.model_validate_json(existing[1])

            root = self._root(report_id)
            latest = conn.execute(
                "SELECT snapshot_json FROM vault_revisions WHERE report_id=? ORDER BY version DESC LIMIT 1",
                (report_id,),
            ).fetchone()
            parent = (
                VaultSnapshot.model_validate_json(latest[0])
                if latest
                else VaultSnapshot.original(root)
            )
            if req.parent_version != parent.version:
                raise IdempotencyConflictError(
                    "The selected parent has changed. Reload the latest version."
                )
            parent_cutoff = parse_as_of_cutoff(parent.as_of)
            if parent_cutoff and cutoff < parent_cutoff:
                raise IdempotencyConflictError("The event cutoff precedes its parent snapshot.")
            event = ShockEvent(
                event_id=f"shock-{uuid.uuid4().hex}",
                report_id=report_id,
                parent_version=parent.version,
                as_of=req.as_of,
                created_at=datetime.now(UTC),
                outcome="quarantined",
                reason="Review required.",
            )
            revised = None
            if req.scenario:
                scenario = req.scenario.model_copy(
                    update={"as_of": req.as_of, "cutoff_mode": root.source_snapshot.cutoff_mode}
                )
                scenario_doc_id = self._import_submission(
                    root, scenario.model_dump_json(), event, scenario=True
                )
                decision = self.graph.get_shield_decision(scenario_doc_id)
                event.shield_decision = decision
                if decision and decision.reason_code == "hypothetical_assumption":
                    event.outcome = "scenario"
                    event.reason = (
                        "Evaluated the hypothetical assumptions in the paper risk simulator."
                    )
                    event.scenario = scenario
                    event.simulation = self.risk.simulate_paper_portfolio(scenario)
                else:
                    event.reason = (
                        decision.reason_detail if decision else "Awaiting Shield screening."
                    )
            else:
                doc_id = req.document_version_id
                if req.unverified_note is not None:
                    doc_id = self._import_submission(root, req.unverified_note, event)
                assert doc_id is not None
                revised = self._evaluate(
                    parent, doc_id, cutoff, root.source_snapshot.cutoff_mode, event
                )
            event.elapsed_ms = round((perf_counter() - started) * 1000, 3)
            conn.execute(
                "INSERT INTO shock_events VALUES (?,?,?,?,?)",
                (event.event_id, report_id, req.idempotency_key, payload, event.model_dump_json()),
            )
            if revised:
                self._append(conn, revised, event)
            return event

    def _import_submission(
        self, root: ResearchReportRecord, text: str, event: ShockEvent, *, scenario: bool = False
    ) -> str:
        company = self.repo.get_company_detail(root.company_id)
        assert company is not None
        manifest = SourceManifest(
            document_id=event.event_id,
            title="Hypothetical paper scenario" if scenario else "ShockLab submission",
            filing_type="paper_scenario" if scenario else "unverified_note",
            issuer=IssuerInput.model_validate(company.model_dump()),
            reporting_scope=root.source_snapshot.reporting_scope,
            period_label="Unspecified",
            publication_time_status="unknown",
            observed_at=event.created_at,
            provider="ShockLab",
            source_trust_tier="hypothetical_scenario" if scenario else "unverified_rumour",
            is_synthetic=scenario,
            attribution="Local submitter",
            usage_basis="Local research review",
            permissions=PermissionMatrix(
                retrieval="allowed",
                retention="allowed",
                model_processing="denied",
                excerpt_display="restricted",
                public_export="denied",
            ),
        )
        # Wrap literal text in a passage. Submitted text cannot supply facts or manifest fields.
        content = json.dumps(
            {
                "submission_id": event.event_id,
                "passages": [{"page_number": 1, "text_content": text}],
            }
        )
        imported = self.atlas.import_bytes(
            manifest=manifest, raw_bytes=content.encode(), media_type="application/json"
        )
        return imported.document_version.document_version_id

    @staticmethod
    def _append(conn: sqlite3.Connection, revised: VaultSnapshot, event: ShockEvent) -> None:
        conn.execute(
            "INSERT INTO vault_revisions VALUES (?,?,?,?)",
            (revised.report_id, revised.version, event.event_id, revised.model_dump_json()),
        )

    def _evaluate(
        self,
        parent: VaultSnapshot,
        doc_id: str,
        cutoff: datetime,
        mode: CutoffMode,
        event: ShockEvent,
    ) -> VaultSnapshot | None:
        doc = self.repo.get_document(doc_id)
        if doc is None or doc.company_id != parent.company_id:
            raise VaultNotFound("Atlas document not found for this issuer")
        shield = self.shield.decision_for_submission(doc)
        event.shield_decision = shield
        if shield.decision != "eligible":
            event.outcome = "rejected" if shield.decision == "rejected" else "quarantined"
            event.reason = shield.reason_detail
            return None
        if not available_at(doc, cutoff, mode):
            event.reason = "This document was unavailable at the event cutoff."
            return None
        if doc_id in parent.source_document_ids:
            event.outcome, event.reason = (
                "no_change",
                "This source version already belongs to the report.",
            )
            return None
        if doc.source_trust_tier not in {"primary_filing", "exchange_disclosure", "synthetic_twin"}:
            event.reason = "This source is ineligible to restate a financial filing."
            return None

        old = parent.growth_calculation
        if (
            len(parent.accepted_claims) != 1
            or parent.accepted_claims[0].candidate.formula_id != "pct_growth_v1"
        ):
            event.rerun_scope = "full_rerun_required"
            event.affected_claim_ids = [c.claim_id for c in parent.accepted_claims]
            event.reason = (
                "Full Council rerun required: parent report extends beyond a single pct_growth_v1 revenue calculation."
            )
            return None
        claim = parent.accepted_claims[0]
        revised_operands: list[FinancialFact] = []
        superseded_pairs: list[tuple[FinancialFact, FinancialFact]] = []
        changed = False
        new_facts = self.repo.list_facts_for_document(doc_id)
        for fid in (old.previous_fact_id, old.current_fact_id):
            found = self.repo.get_fact_with_document(fid) if fid else None
            if not found:
                event.reason = "A parent calculation operand could not be resolved."
                return None
            original, prior_doc = found
            matches = [f for f in new_facts if period_key(f) == period_key(original)]
            if not matches:
                revised_operands.append(original)
                continue
            if (
                len(matches) != 1
                or not matches[0].is_hand_checked
                or matches[0].excerpt_restricted
                or prior_doc.document_id != doc.document_id
                or prior_doc.provider != doc.provider
                or prior_doc.is_synthetic != doc.is_synthetic
                or prior_doc.version_number >= doc.version_number
                or not prior_doc.published_at
                or not doc.published_at
                or doc.published_at <= prior_doc.published_at
            ):
                event.reason = (
                    "Restatement needs a unique checked cell in a later version of the same filing."
                )
                return None
            replacement = matches[0]
            if replacement.value_decimal != original.value_decimal:
                if not doc.is_synthetic:
                    witness = self._corroborating_source(doc, replacement, cutoff, mode)
                    if witness is None:
                        event.reason = "Genuine corrections require independent eligible primary-source corroboration."
                        return None
                    if witness not in event.corroborating_document_ids:
                        event.corroborating_document_ids.append(witness)
                impacted, _ = self.graph.find_affected_claims(f"fact:{original.fact_id}")
                if claim.claim_id not in impacted:
                    event.reason = "The graph could not resolve the parent claim dependency."
                    return None
                superseded_pairs.append((original, replacement))
                changed = True
            revised_operands.append(replacement)

        if not changed:
            event.outcome, event.reason = "no_change", "No cited revenue operand changed."
            return None
        result = compute_revenue_growth(
            revised_operands, reporting_scope=claim.candidate.claimed_reporting_scope
        )
        pct = result.percentage_change
        if pct is None or old.percentage_change is None:
            event.reason = result.unavailable_reason or "Comparable receipts are unavailable."
            return None
        candidate = claim.candidate.model_copy(
            update={
                "candidate_id": None,
                "cited_fact_ids": [f.fact_id for f in revised_operands],
                "cited_passage_ids": [],
                "claimed_value": pct,
                "as_of": event.as_of,
                "claimed_periods": [f.period_label for f in revised_operands],
                "statement": f"{claim.candidate.claimed_entity} revenue changed by {pct}% from {result.previous_period} to {result.current_period}.",
            }
        )
        verified = self.verifier.verify_claim(candidate)
        if verified.decision.status != "supported":
            event.reason = "Verifier held the revised claim: " + " ".join(
                verified.decision.failure_reasons
            )
            return None

        for original, replacement in superseded_pairs:
            self.graph.add_supersedes_edge(
                company_id=parent.company_id,
                new_fact=replacement,
                old_fact=original,
            )
            event.superseded_fact_ids.append(original.fact_id)

        event.outcome = "revised"
        event.rerun_scope = "affected_dependants"
        event.reason = "Recomputed the dependent revenue receipt and verified its revised claim."
        event.affected_claim_ids = [claim.claim_id]
        event.revised_claim_ids = [verified.claim_id]
        event.before, event.after = old, result
        event.change_percentage_points = pct - old.percentage_change
        event.new_version = parent.version + 1
        return parent.model_copy(
            update={
                "version": event.new_version,
                "initiating_event_id": event.event_id,
                "growth_calculation": result,
                "as_of": event.as_of,
                "published_at": event.created_at,
                "accepted_claims": [
                    VerifiedReportClaim(
                        claim_id=verified.claim_id,
                        candidate=candidate,
                        verification=verified.decision,
                    )
                ],
                "source_document_ids": list(
                    dict.fromkeys(
                        [f.document_version_id for f in revised_operands]
                        + event.corroborating_document_ids
                    )
                ),
            }
        )

    def _corroborating_source(
        self, doc: DocumentVersion, replacement: FinancialFact, cutoff: datetime, mode: CutoffMode
    ) -> str | None:
        for source_id in doc.corroborated_by_document_ids:
            other = self.repo.get_document(source_id)
            if (
                not other
                or other.is_synthetic
                or other.source_trust_tier not in {"primary_filing", "exchange_disclosure"}
                or not doc.source_origin_id
                or not other.source_origin_id
                or other.source_origin_id == doc.source_origin_id
                or other.content_sha256 == doc.content_sha256
                or not available_at(other, cutoff, mode)
                or self.shield.decision_for_submission(other).decision != "eligible"
            ):
                continue
            facts = self.repo.list_facts_for_document(source_id)
            matches = [f for f in facts if period_key(f) == period_key(replacement)]
            if (
                len(matches) == 1
                and matches[0].is_hand_checked
                and not matches[0].excerpt_restricted
                and matches[0].value_decimal == replacement.value_decimal
            ):
                return source_id
        return None
