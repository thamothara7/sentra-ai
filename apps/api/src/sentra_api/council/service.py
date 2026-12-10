"""Council orchestrator: durable checkpoints, bounded calls, max 1 revision, Verifier gate."""

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from sentra_api.config import SentraSettings
from sentra_api.contracts.phase4 import CandidateClaim, EvidenceBundle, LensQueryRequest
from sentra_api.contracts.phase5 import (
    AnalystArgument,
    CreateResearchRunRequest,
    ModelExecutionMetadata,
    ResearchReportRecord,
    ResearchRunDetailResponse,
    SourceSnapshot,
    VerifiedReportClaim,
)
from sentra_api.contracts.temporal import parse_as_of_cutoff
from sentra_api.council.provider import (
    CouncilModelProvider,
    DeterministicFixtureProvider,
    OpenAICompatibleProvider,
    UnavailableModelProviderError,
)
from sentra_api.lens.service import LensService
from sentra_api.quant.service import compute_revenue_growth
from sentra_api.storage.phase5_repo import Phase5Repository
from sentra_api.verifier.service import VerifierService


class InvalidRunResumeError(Exception):
    """Raised when a run cannot be resumed (not found or terminal non-paused state)."""


class CouncilService:
    """Executes bounded multi-role research runs with SQLite checkpoints and Verifier gates."""

    def __init__(
        self,
        *,
        settings: SentraSettings,
        phase5_repo: Phase5Repository,
        lens: LensService,
        verifier: VerifierService,
        fixture_provider: CouncilModelProvider | None = None,
        live_provider: CouncilModelProvider | None = None,
    ) -> None:
        self._settings = settings
        self._p5 = phase5_repo
        self._lens = lens
        self._verifier = verifier
        self._fixture_provider: CouncilModelProvider = (
            fixture_provider or DeterministicFixtureProvider()
        )
        self._live_provider: CouncilModelProvider = live_provider or OpenAICompatibleProvider(
            provider_id=settings.model_provider,
            base_url=settings.model_base_url,
            api_key=settings.resolved_model_api_key(),
            model_id=settings.model_name,
            timeout_seconds=settings.model_timeout_seconds,
            max_tokens=settings.model_max_tokens,
        )

    def prepare_run(
        self, req: CreateResearchRunRequest
    ) -> tuple[ResearchRunDetailResponse, dict[str, Any], bool]:
        parse_as_of_cutoff(req.as_of)
        payload_for_fingerprint = req.model_copy(update={"async_execution": False})
        fingerprint = hashlib.sha256(
            payload_for_fingerprint.model_dump_json().encode("utf-8")
        ).hexdigest()
        run_id = f"run-{uuid.uuid4().hex[:12]}"
        initial_checkpoint: dict[str, Any] = {
            "completed_steps": [],
            "calls_used": 0,
            "revisions_used": 0,
            "call_budget": req.call_budget,
            "provider_mode": req.provider_mode,
            "stop_after_stage": req.stop_after_stage,
        }
        summary, created = self._p5.create_or_get_idempotent_run(
            run_id=run_id,
            req=req,
            request_fingerprint=fingerprint,
            checkpoint=initial_checkpoint,
        )
        if not created:
            detail = self._p5.get_run_detail(summary.run_id)
            assert detail is not None
            return detail, detail.checkpoint_state, False

        self._p5.append_event(
            run_id=run_id,
            stage="run_started",
            status="info",
            detail=f"Started research run for {req.company_id} (cutoff={req.as_of or 'latest'})",
        )
        detail = self._p5.get_run_detail(run_id)
        assert detail is not None
        return detail, initial_checkpoint, True

    def execute_prepared(
        self,
        run_id: str,
        req: CreateResearchRunRequest,
        checkpoint: dict[str, Any],
    ) -> ResearchRunDetailResponse:
        return self._execute_from_checkpoint(run_id=run_id, req=req, checkpoint=checkpoint)

    def start_run(self, req: CreateResearchRunRequest) -> ResearchRunDetailResponse:
        detail, checkpoint, should_execute = self.prepare_run(req)
        if not should_execute:
            return detail
        return self.execute_prepared(detail.run.run_id, req, checkpoint)

    def prepare_resume(
        self, run_id: str
    ) -> tuple[ResearchRunDetailResponse, CreateResearchRunRequest | None, dict[str, Any], bool]:
        detail = self._p5.get_run_detail(run_id)
        if detail is None:
            raise InvalidRunResumeError(f"Research run {run_id!r} not found")
        if detail.run.status == "published":
            return detail, None, detail.checkpoint_state, False
        if detail.run.status != "paused":
            raise InvalidRunResumeError(
                f"Research run {run_id!r} is in terminal status {detail.run.status!r} and cannot resume"
            )

        checkpoint = dict(detail.checkpoint_state)
        checkpoint["stop_after_stage"] = None
        if not self._p5.claim_paused_run_for_resume(run_id=run_id, checkpoint=checkpoint):
            latest = self._p5.get_run_detail(run_id)
            if latest is not None and latest.run.status == "published":
                return latest, None, latest.checkpoint_state, False
            raise InvalidRunResumeError(
                f"Research run {run_id!r} could not be claimed for resume (already running or terminal)"
            )

        req = CreateResearchRunRequest(
            company_id=detail.run.company_id,
            question=detail.run.question,
            as_of=detail.run.as_of,
            cutoff_mode=detail.run.cutoff_mode,
            reporting_scope=detail.run.reporting_scope,
            provider_mode=checkpoint.get("provider_mode", "auto"),
            call_budget=int(checkpoint.get("call_budget", 6)),
            stop_after_stage=None,
        )
        self._p5.append_event(
            run_id=run_id,
            stage="run_resumed",
            status="info",
            detail=f"Resumed run from checkpoint (completed={checkpoint.get('completed_steps', [])})",
        )
        updated = self._p5.get_run_detail(run_id)
        assert updated is not None
        return updated, req, checkpoint, True

    def resume_run(self, run_id: str) -> ResearchRunDetailResponse:
        detail, req, checkpoint, should_execute = self.prepare_resume(run_id)
        if not should_execute or req is None:
            return detail
        return self.execute_prepared(run_id, req, checkpoint)

    def _select_provider(
        self,
        *,
        provider_mode: str,
        bundle: EvidenceBundle,
    ) -> CouncilModelProvider:
        if provider_mode == "fixture_only":
            return self._fixture_provider
        if provider_mode == "live_required":
            return self._live_provider
        # auto: use live provider only when configured AND all eligible docs allow model_processing
        live_ready = bool(self._settings.resolved_model_api_key() and self._settings.model_base_url)
        all_permitted = all(
            d.permissions.model_processing == "allowed" for d in bundle.eligible_documents
        )
        if live_ready and all_permitted:
            return self._live_provider
        return self._fixture_provider

    def _execute_from_checkpoint(
        self,
        *,
        run_id: str,
        req: CreateResearchRunRequest,
        checkpoint: dict[str, Any],
    ) -> ResearchRunDetailResponse:
        active_role: str | None = None
        active_provider_id: str = self._fixture_provider.provider_id
        active_model_id: str = self._fixture_provider.model_id
        try:
            bundle = self._lens.retrieve_bundle(
                LensQueryRequest(
                    company_id=req.company_id,
                    question=req.question,
                    as_of=req.as_of,
                    cutoff_mode=req.cutoff_mode,
                    reporting_scope=req.reporting_scope,
                    limit=10,
                )
            )
            has_demo = any(d.is_synthetic for d in bundle.eligible_documents)
            has_genuine = any(not d.is_synthetic for d in bundle.eligible_documents)
            if has_demo and has_genuine:
                snapshot_mode: Literal["DEMO DATA", "GENUINE FILING", "MIXED"] = "MIXED"
            elif has_genuine:
                snapshot_mode = "GENUINE FILING"
            else:
                snapshot_mode = "DEMO DATA"

            snapshot = SourceSnapshot(
                bundle_id=bundle.bundle_id,
                company_id=bundle.company_id,
                as_of=bundle.as_of,
                cutoff_mode=bundle.cutoff_mode,
                reporting_scope=req.reporting_scope,
                eligible_document_ids=[d.document_version_id for d in bundle.eligible_documents],
                independent_origin_count=bundle.independent_origin_count,
                excluded_quarantined_ids=[e.document_version_id for e in bundle.excluded_quarantined],
                excluded_cutoff_count=bundle.excluded_cutoff_count,
                excluded_unknown_publication_count=bundle.excluded_unknown_publication_count,
                data_mode=snapshot_mode,
            )

            if "lens" not in checkpoint["completed_steps"]:
                self._p5.update_run_state(run_id=run_id, source_snapshot=snapshot)
                self._p5.append_event(
                    run_id=run_id,
                    stage="lens_bundle_built",
                    status="completed",
                    detail=(
                        f"Scoped {len(bundle.eligible_documents)} eligible document(s) across "
                        f"{bundle.independent_origin_count} origin(s); excluded "
                        f"{len(bundle.excluded_quarantined)} quarantined and {bundle.excluded_cutoff_count} post-cutoff"
                    ),
                )
                checkpoint["completed_steps"].append("lens")

            if not bundle.eligible_documents or (not bundle.facts and not bundle.ranked_passages):
                reason = (
                    "No eligible pre-cutoff evidence found for the selected company, scope, and as-of date."
                )
                self._p5.append_event(
                    run_id=run_id,
                    stage="insufficient_evidence",
                    status="warning",
                    detail=reason,
                )
                self._p5.update_run_state(
                    run_id=run_id,
                    status="insufficient_evidence",
                    source_snapshot=snapshot,
                    checkpoint=checkpoint,
                    error_code="insufficient_evidence",
                    error_message=reason,
                )
                detail = self._p5.get_run_detail(run_id)
                assert detail is not None
                return detail

            growth = compute_revenue_growth(bundle.facts, reporting_scope=req.reporting_scope)
            if "quant" not in checkpoint["completed_steps"]:
                self._p5.update_run_state(run_id=run_id, growth=growth)
                self._p5.append_event(
                    run_id=run_id,
                    stage="quant_computed",
                    status="completed" if growth.status == "computed" else "warning",
                    detail=(
                        f"Computed revenue growth = {growth.percentage_change}% ({growth.previous_period} -> {growth.current_period})"
                        if growth.status == "computed"
                        else (growth.unavailable_reason or "Growth unavailable")
                    ),
                )
                checkpoint["completed_steps"].append("quant")

            provider = self._select_provider(provider_mode=req.provider_mode, bundle=bundle)
            active_provider_id = provider.provider_id
            active_model_id = provider.model_id
            self._p5.update_run_state(run_id=run_id, execution_mode=provider.execution_mode)

            existing_detail = self._p5.get_run_detail(run_id)
            assert existing_detail is not None
            arguments_by_role: dict[str, AnalystArgument] = {
                a.role: a for a in existing_detail.arguments if a.status == "submitted"
            }
            judge_synthesis = existing_detail.judge_synthesis

            analyst_roles: tuple[Literal["bull", "bear", "skeptic"], ...] = (
                "bull",
                "bear",
                "skeptic",
            )
            for role in analyst_roles:
                if role in checkpoint["completed_steps"] and role in arguments_by_role:
                    continue
                active_role = role
                self._check_budget(checkpoint)
                arg = provider.run_analyst(
                    role=role,
                    bundle=bundle,
                    growth=growth,
                )
                active_role = None
                checkpoint["calls_used"] += 1
                arguments_by_role[role] = arg
                self._p5.save_role_output(
                    run_id=run_id,
                    role=role,
                    revision=0,
                    provider_id=provider.provider_id,
                    model_id=provider.model_id,
                    output_json=arg.model_dump_json(),
                )
                checkpoint["completed_steps"].append(role)
                self._p5.update_run_state(run_id=run_id, checkpoint=checkpoint)
                self._p5.append_event(
                    run_id=run_id,
                    stage=f"analyst_{role}_completed",
                    status="completed",
                    detail=arg.stance_summary,
                )
                if checkpoint.get("stop_after_stage") == role:
                    self._p5.update_run_state(run_id=run_id, status="paused", checkpoint=checkpoint)
                    self._p5.append_event(
                        run_id=run_id,
                        stage="run_paused",
                        status="paused",
                        detail=f"Paused at checkpoint after {role}",
                    )
                    paused = self._p5.get_run_detail(run_id)
                    assert paused is not None
                    return paused

            ordered_args = [
                arguments_by_role[r] for r in ("bull", "bear", "skeptic") if r in arguments_by_role
            ]

            if "judge" not in checkpoint["completed_steps"] or judge_synthesis is None:
                active_role = "judge"
                self._check_budget(checkpoint)
                judge_synthesis = provider.run_judge(
                    bundle=bundle,
                    growth=growth,
                    arguments=ordered_args,
                    revision=0,
                    revision_feedback=None,
                )
                active_role = None
                checkpoint["calls_used"] += 1
                self._p5.save_role_output(
                    run_id=run_id,
                    role="judge",
                    revision=0,
                    provider_id=provider.provider_id,
                    model_id=provider.model_id,
                    output_json=judge_synthesis.model_dump_json(),
                )
                checkpoint["completed_steps"].append("judge")
                self._p5.update_run_state(run_id=run_id, checkpoint=checkpoint)
                self._p5.append_event(
                    run_id=run_id,
                    stage="judge_synthesized",
                    status="completed",
                    detail=f"Judge proposed {len(judge_synthesis.proposed_claims)} claim(s) and {len(judge_synthesis.open_questions)} open question(s)",
                )
                if checkpoint.get("stop_after_stage") == "judge":
                    self._p5.update_run_state(run_id=run_id, status="paused", checkpoint=checkpoint)
                    self._p5.append_event(
                        run_id=run_id,
                        stage="run_paused",
                        status="paused",
                        detail="Paused at checkpoint after judge",
                    )
                    paused = self._p5.get_run_detail(run_id)
                    assert paused is not None
                    return paused

            # Verifier gate + at most 1 revision
            accepted_claims, failures = self._verify_claims(
                run_id=run_id,
                claims=judge_synthesis.proposed_claims,
            )
            self._p5.append_event(
                run_id=run_id,
                stage="verifier_checked",
                status="completed" if not failures and accepted_claims else "warning",
                detail=(
                    f"Verifier accepted {len(accepted_claims)} claim(s), rejected {len(failures)}"
                ),
            )

            if (failures or not accepted_claims) and checkpoint["revisions_used"] < 1:
                feedback = failures or ["No verified claims were produced; revise using only supported evidence."]
                active_role = "judge"
                self._check_budget(checkpoint)
                checkpoint["revisions_used"] += 1
                self._p5.append_event(
                    run_id=run_id,
                    stage="revision_requested",
                    status="warning",
                    detail="Triggering single bounded Judge revision: " + "; ".join(feedback),
                )
                judge_synthesis = provider.run_judge(
                    bundle=bundle,
                    growth=growth,
                    arguments=ordered_args,
                    revision=1,
                    revision_feedback=feedback,
                )
                active_role = None
                checkpoint["calls_used"] += 1
                self._p5.save_role_output(
                    run_id=run_id,
                    role="judge",
                    revision=1,
                    provider_id=provider.provider_id,
                    model_id=provider.model_id,
                    output_json=judge_synthesis.model_dump_json(),
                )
                accepted_claims, failures = self._verify_claims(
                    run_id=run_id,
                    claims=judge_synthesis.proposed_claims,
                )
                self._p5.append_event(
                    run_id=run_id,
                    stage="verifier_rechecked",
                    status="completed" if not failures and accepted_claims else "failed",
                    detail=(
                        f"Post-revision Verifier accepted {len(accepted_claims)} claim(s), rejected {len(failures)}"
                    ),
                )

            if failures or not accepted_claims:
                err_code = "verification_failed" if failures else "insufficient_evidence"
                err_msg = (
                    "; ".join(failures)
                    if failures
                    else "No claims could be verified from eligible evidence."
                )
                self._p5.update_run_state(
                    run_id=run_id,
                    status="failed" if failures else "insufficient_evidence",
                    checkpoint=checkpoint,
                    error_code=err_code,
                    error_message=err_msg,
                )
                self._p5.append_event(
                    run_id=run_id,
                    stage="run_failed",
                    status="failed",
                    detail=err_msg,
                )
                failed_detail = self._p5.get_run_detail(run_id)
                assert failed_detail is not None
                return failed_detail

            model_meta = ModelExecutionMetadata(
                execution_mode=provider.execution_mode,
                provider_id=provider.provider_id,
                model_id=provider.model_id,
                call_budget=req.call_budget,
                calls_used=int(checkpoint["calls_used"]),
                revisions_used=int(checkpoint["revisions_used"]),
                max_tokens=self._settings.model_max_tokens,
                timeout_seconds=self._settings.model_timeout_seconds,
            )
            report = ResearchReportRecord(
                report_id=f"rpt-{uuid.uuid4().hex[:12]}",
                run_id=run_id,
                company_id=req.company_id,
                version="v1",
                question=req.question,
                data_mode=snapshot_mode,
                execution_mode=provider.execution_mode,
                executive_summary=judge_synthesis.executive_summary,
                disagreement_summary=judge_synthesis.disagreement_summary,
                growth_calculation=growth,
                accepted_claims=accepted_claims,
                open_questions=judge_synthesis.open_questions,
                arguments=ordered_args,
                source_snapshot=snapshot,
                model_metadata=model_meta,
                published_at=datetime.now(UTC),
            )
            checkpoint["completed_steps"].append("published")
            self._p5.publish_report_atomically(report=report, checkpoint=checkpoint)
            published_detail = self._p5.get_run_detail(run_id)
            assert published_detail is not None
            return published_detail

        except UnavailableModelProviderError as exc:
            if active_role == "bull" or active_role == "bear" or active_role == "skeptic":
                checkpoint["failed_role"] = active_role
                failed_arg = AnalystArgument(
                    role=active_role,
                    status="failed",
                    stance_summary=exc.message,
                    argument=exc.message,
                    counterargument="",
                )
                self._p5.save_role_output(
                    run_id=run_id,
                    role=active_role,
                    revision=0,
                    provider_id=active_provider_id,
                    model_id=active_model_id,
                    output_json=failed_arg.model_dump_json(),
                )
            elif active_role is not None:
                checkpoint["failed_role"] = active_role
            self._p5.append_event(
                run_id=run_id,
                stage="model_unavailable",
                status="failed",
                detail=f"{exc.error_code}: {exc.message}",
            )
            self._p5.update_run_state(
                run_id=run_id,
                status="failed",
                checkpoint=checkpoint,
                error_code=exc.error_code,
                error_message=exc.message,
            )
            failed_detail = self._p5.get_run_detail(run_id)
            assert failed_detail is not None
            return failed_detail
        except Exception as exc:
            err_msg = str(exc) or type(exc).__name__
            self._p5.append_event(
                run_id=run_id,
                stage="run_failed",
                status="failed",
                detail=f"run_execution_error: {err_msg}",
            )
            self._p5.update_run_state(
                run_id=run_id,
                status="failed",
                checkpoint=checkpoint,
                error_code="run_execution_error",
                error_message=err_msg,
            )
            failed_detail = self._p5.get_run_detail(run_id)
            assert failed_detail is not None
            return failed_detail

    @staticmethod
    def _check_budget(checkpoint: dict[str, Any]) -> None:
        if int(checkpoint["calls_used"]) >= int(checkpoint["call_budget"]):
            raise UnavailableModelProviderError(
                error_code="call_budget_exceeded",
                message=f"Model call budget ({checkpoint['call_budget']}) exhausted before completion",
                status_code=503,
            )

    def _verify_claims(
        self,
        *,
        run_id: str,
        claims: list[CandidateClaim],
    ) -> tuple[list[VerifiedReportClaim], list[str]]:
        accepted: list[VerifiedReportClaim] = []
        failures: list[str] = []
        for idx, cand in enumerate(claims):
            bound = cand.model_copy(
                update={"candidate_id": cand.candidate_id or f"{run_id}-clm-{idx + 1}"}
            )
            ver = self._verifier.verify_claim(bound)
            if ver.decision.status == "supported":
                accepted.append(
                    VerifiedReportClaim(
                        claim_id=ver.claim_id,
                        candidate=bound,
                        verification=ver.decision,
                    )
                )
            else:
                reason = "; ".join(ver.decision.failure_reasons) or ver.decision.status
                failures.append(f"Claim {ver.claim_id} rejected ({reason})")
        return accepted, failures
