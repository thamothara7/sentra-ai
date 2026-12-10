"""Provider adapters for Council roles with strict schema, budget, timeout, and privacy guards."""

import json
import re
from typing import TYPE_CHECKING, Any, Literal, Protocol

import httpx

from sentra_api.contracts.phase4 import CandidateClaim, EvidenceBundle
from sentra_api.contracts.phase5 import (
    AnalystArgument,
    ExecutionMode,
    GrowthCalculationResult,
    JudgeSynthesis,
    OpenQuestion,
)

if TYPE_CHECKING:
    from sentra_api.storage.sqlite import SentraRepository

_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)


class UnavailableModelProviderError(Exception):
    """Raised when a model provider is unconfigured, forbidden by rights, or unreachable."""

    def __init__(self, *, error_code: str, message: str, status_code: int = 503) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.message = message
        self.status_code = status_code


class CouncilModelProvider(Protocol):
    """Typed boundary implemented by fixture and live HTTP model providers."""

    @property
    def execution_mode(self) -> ExecutionMode: ...

    @property
    def provider_id(self) -> str: ...

    @property
    def model_id(self) -> str: ...

    def run_analyst(
        self,
        *,
        role: Literal["bull", "bear", "skeptic"],
        bundle: EvidenceBundle,
        growth: GrowthCalculationResult,
    ) -> AnalystArgument: ...

    def run_judge(
        self,
        *,
        bundle: EvidenceBundle,
        growth: GrowthCalculationResult,
        arguments: list[AnalystArgument],
        revision: int,
        revision_feedback: list[str] | None,
    ) -> JudgeSynthesis: ...


def _strip_private_reasoning(text: str) -> str:
    no_think = _THINK_BLOCK_RE.sub("", text).strip()
    return _CODE_FENCE_RE.sub("", no_think).strip()


def _find_company_label(bundle: EvidenceBundle) -> str:
    if bundle.eligible_documents:
        return bundle.eligible_documents[0].company_id
    return bundle.company_id


class DeterministicFixtureProvider:
    """Offline, repeatable fixture provider for Phase 5 verification and fixture-only runs."""

    execution_mode: ExecutionMode = "fixture_only"
    provider_id: str = "deterministic-fixture"
    model_id: str = "sentra-deterministic-council-v1"

    def run_analyst(
        self,
        *,
        role: Literal["bull", "bear", "skeptic"],
        bundle: EvidenceBundle,
        growth: GrowthCalculationResult,
    ) -> AnalystArgument:
        fact_ids = [
            fid
            for fid in (growth.previous_fact_id, growth.current_fact_id)
            if fid is not None
        ]
        if not fact_ids:
            fact_ids = [f.fact_id for f in bundle.facts[:2]]
        passage_ids = [p.passage.passage_id for p in bundle.ranked_passages[:2]]
        scope = bundle.eligible_documents[0].reporting_scope if bundle.eligible_documents else "Consolidated"
        has_profit_facts = any(
            f.metric_key in {"net_profit", "operating_profit", "gross_profit", "total_expenses"}
            for f in bundle.facts
        )

        if role == "bull":
            if growth.status == "computed" and growth.percentage_change is not None:
                stance = (
                    f"Top-line revenue changed by {growth.percentage_change}% "
                    f"({growth.previous_period} to {growth.current_period})."
                )
                argument = (
                    f"{scope} revenue moved from {growth.previous_value} {growth.unit} in "
                    f"{growth.previous_period} to {growth.current_value} {growth.unit} in "
                    f"{growth.current_period}, a computed change of {growth.percentage_change}%."
                )
            else:
                stance = "Insufficient comparable revenue figures to establish a growth trend."
                argument = (
                    "Eligible evidence contains narrative disclosures or single-period figures without two comparable revenue cells."
                )
            return AnalystArgument(
                role="bull",
                stance_summary=stance,
                argument=argument,
                assumptions=[f"Assumes {scope} figures follow consistent accounting policies across periods."],
                evidence_fact_ids=fact_ids,
                evidence_passage_ids=passage_ids,
                counterargument="Revenue trajectory alone does not establish cost discipline or net profitability.",
                open_questions=[] if has_profit_facts else ["Are comparable expense or margin figures available?"],
            )

        if role == "bear":
            if has_profit_facts:
                stance = "Cost structure and margin pressure require verification against expense disclosures."
                argument = "Profitability facts are present in the bundle and must be weighed against revenue scale."
            else:
                stance = "Profitability cannot be concluded because expense and margin figures are missing."
                argument = (
                    "The eligible evidence bundle lacks comparable expense, operating profit, or net profit figures; "
                    "inferring improved profitability from revenue alone would be unsupported."
                )
            return AnalystArgument(
                role="bear",
                stance_summary=stance,
                argument=argument,
                assumptions=["Treats omitted cost schedules as unresolved uncertainty rather than benign."],
                evidence_fact_ids=fact_ids,
                evidence_passage_ids=passage_ids,
                counterargument="Top-line expansion remains factual where cited table cells agree.",
                open_questions=["Did profitability improve after accounting for operating costs and taxes?"],
            )

        # skeptic
        excluded_note = (
            f" Excluded {len(bundle.excluded_quarantined)} quarantined and "
            f"{bundle.excluded_cutoff_count} post-cutoff document(s)."
        )
        return AnalystArgument(
            role="skeptic",
            stance_summary=(
                f"Checked {bundle.raw_sources_count} eligible source(s) across "
                f"{bundle.independent_origin_count} independent origin(s)."
            ),
            argument=(
                f"Verified reporting scope ({scope}), cutoff ({bundle.as_of or 'latest'}, {bundle.cutoff_mode}), "
                f"and operand unit consistency.{excluded_note}"
            ),
            assumptions=["Requires exact entity, scope, period, and unit alignment before publication."],
            evidence_fact_ids=fact_ids,
            evidence_passage_ids=passage_ids,
            counterargument="If comparable cells and provenance resolve cleanly, the numeric finding holds.",
            open_questions=["Have any later restatements superseded the cited period cells?"],
        )

    def run_judge(
        self,
        *,
        bundle: EvidenceBundle,
        growth: GrowthCalculationResult,
        arguments: list[AnalystArgument],
        revision: int,
        revision_feedback: list[str] | None,
    ) -> JudgeSynthesis:
        del revision, revision_feedback
        doc = bundle.eligible_documents[0] if bundle.eligible_documents else None
        scope = doc.reporting_scope if doc else "Consolidated"
        issuer_label = _find_company_label(bundle)

        proposed_claims: list[CandidateClaim] = []
        if (
            growth.status == "computed"
            and growth.previous_fact_id
            and growth.current_fact_id
            and growth.previous_period
            and growth.current_period
            and growth.percentage_change is not None
        ):
            verb = "declined" if growth.percentage_change < 0 else "grew"
            pct_display = abs(growth.percentage_change) if growth.percentage_change < 0 else growth.percentage_change
            statement = (
                f"{issuer_label} {scope.lower()} revenue {verb} by {pct_display}% "
                f"from {growth.previous_value} {growth.unit} in {growth.previous_period} "
                f"to {growth.current_value} {growth.unit} in {growth.current_period}."
            )
            proposed_claims.append(
                CandidateClaim(
                    claim_type="growth_calculation",
                    company_id=bundle.company_id,
                    as_of=bundle.as_of,
                    cutoff_mode=bundle.cutoff_mode,
                    statement=statement,
                    cited_fact_ids=[growth.previous_fact_id, growth.current_fact_id],
                    claimed_entity=issuer_label,
                    claimed_reporting_scope=scope,
                    claimed_periods=[growth.previous_period, growth.current_period],
                    claimed_unit=growth.unit,
                    claimed_value=growth.percentage_change,
                    formula_id="pct_growth_v1",
                )
            )
        elif not proposed_claims and bundle.ranked_passages:
            top_passage = bundle.ranked_passages[0].passage
            snippet = " ".join(top_passage.text_content.split()[:28]).strip()
            if snippet:
                proposed_claims.append(
                    CandidateClaim(
                        claim_type="narrative_disclosure",
                        company_id=bundle.company_id,
                        as_of=bundle.as_of,
                        cutoff_mode=bundle.cutoff_mode,
                        statement=f"{issuer_label} {scope.lower()} disclosure: {snippet}",
                        cited_passage_ids=[top_passage.passage_id],
                        claimed_entity=issuer_label,
                        claimed_reporting_scope=scope,
                        claimed_periods=[doc.period_label] if doc else [],
                    )
                )

        has_profit_facts = any(
            f.metric_key in {"net_profit", "operating_profit", "gross_profit", "total_expenses"}
            for f in bundle.facts
        )
        open_questions: list[OpenQuestion] = []
        if not has_profit_facts:
            open_questions.append(
                OpenQuestion(
                    question_id="oq-profitability",
                    question="Did profitability improve?",
                    reason=(
                        "Eligible filings supply revenue figures but lack comparable expense or profit margin cells."
                    ),
                    needed_evidence=(
                        "Comparable consolidated operating expenses, operating profit, or net profit cells for both periods."
                    ),
                )
            )

        bull_note = next((a.stance_summary for a in arguments if a.role == "bull"), "")
        bear_note = next((a.stance_summary for a in arguments if a.role == "bear"), "")
        summary = (
            f"{bull_note} Profitability remains unresolved without comparable cost or margin disclosures."
            if not has_profit_facts
            else f"{bull_note} Margin disclosures are available for inspection."
        )
        return JudgeSynthesis(
            executive_summary=summary.strip(),
            disagreement_summary=f"Bull: {bull_note} Bear: {bear_note}".strip(),
            proposed_claims=proposed_claims,
            open_questions=open_questions,
        )


class OpenAICompatibleProvider:
    """Authorized external HTTP model adapter with strict bounds and credential isolation."""

    execution_mode: ExecutionMode = "authorized_live"

    def __init__(
        self,
        *,
        provider_id: str,
        base_url: str | None,
        api_key: str | None,
        model_id: str,
        timeout_seconds: float,
        max_tokens: int,
        transport: httpx.BaseTransport | None = None,
        repo: "SentraRepository | None" = None,
    ) -> None:
        self._provider_id = provider_id
        self._base_url = (base_url or "").rstrip("/")
        self._api_key = api_key
        self._model_id = model_id
        self._timeout = timeout_seconds
        self._max_tokens = max_tokens
        self._transport = transport
        self._repo = repo

    @property
    def provider_id(self) -> str:
        return self._provider_id

    @property
    def model_id(self) -> str:
        return self._model_id

    def _ensure_authorized(self, bundle: EvidenceBundle) -> None:
        if not self._base_url or not self._api_key:
            raise UnavailableModelProviderError(
                error_code="model_provider_unconfigured",
                message="External model provider requires SENTRA_MODEL_BASE_URL and SENTRA_MODEL_API_KEY",
                status_code=503,
            )
        disallowed = [
            doc.document_version_id
            for doc in bundle.eligible_documents
            if doc.permissions.model_processing != "allowed"
        ]
        if disallowed:
            raise UnavailableModelProviderError(
                error_code="model_processing_not_permitted",
                message=(
                    "Source rights do not allow sending document(s) to an external model provider: "
                    + ", ".join(disallowed)
                ),
                status_code=403,
            )

    def _chat_json(self, *, system_prompt: str, user_payload: dict[str, Any]) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        body = {
            "model": self._model_id,
            "max_tokens": self._max_tokens,
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload, default=str)},
            ],
        }
        try:
            with httpx.Client(timeout=self._timeout, transport=self._transport) as client:
                resp = client.post(f"{self._base_url}/chat/completions", headers=headers, json=body)
        except httpx.TimeoutException as exc:
            self._record_model_telemetry(
                status="unavailable",
                error_code="model_timeout",
                error_message=f"Model provider timed out after {self._timeout}s",
                success=False,
            )
            raise UnavailableModelProviderError(
                error_code="model_timeout",
                message=f"Model provider timed out after {self._timeout}s",
                status_code=504,
            ) from exc
        except httpx.HTTPError as exc:
            self._record_model_telemetry(
                status="unavailable",
                error_code="model_connection_error",
                error_message=f"Model provider request failed: {type(exc).__name__}",
                success=False,
            )
            raise UnavailableModelProviderError(
                error_code="model_connection_error",
                message=f"Model provider request failed: {type(exc).__name__}",
                status_code=502,
            ) from exc

        if resp.status_code >= 400:
            self._record_model_telemetry(
                status="unavailable",
                error_code=f"model_http_{resp.status_code}",
                error_message=f"Model provider returned HTTP {resp.status_code}",
                success=False,
            )
            raise UnavailableModelProviderError(
                error_code=f"model_http_{resp.status_code}",
                message=f"Model provider returned HTTP {resp.status_code}",
                status_code=502 if resp.status_code < 500 else 503,
            )

        try:
            data = resp.json()
            raw_content = str(data["choices"][0]["message"]["content"])
            cleaned = _strip_private_reasoning(raw_content)
            parsed = json.loads(cleaned)
            if not isinstance(parsed, dict):
                raise ValueError("Model JSON output must be an object")
            self._record_model_telemetry(
                status="healthy",
                error_code=None,
                error_message=f"Active model: {self._model_id}",
                success=True,
            )
            return parsed
        except Exception as exc:
            self._record_model_telemetry(
                status="degraded",
                error_code="model_invalid_output",
                error_message=f"Model provider returned invalid structured JSON: {exc}",
                success=False,
            )
            raise UnavailableModelProviderError(
                error_code="model_invalid_output",
                message=f"Model provider returned invalid structured JSON: {exc}",
                status_code=502,
            ) from exc

    def _record_model_telemetry(
        self,
        *,
        status: Literal["healthy", "degraded", "unavailable"],
        error_code: str | None,
        error_message: str | None,
        success: bool,
    ) -> None:
        if self._repo is None:
            return
        self._repo.upsert_provider_status(
            provider_id="model-provider",
            provider_name="External Council Model Provider",
            provider_kind="model_provider",
            status=status,
            terms_summary="Authorized external model endpoint configured via SENTRA_MODEL_BASE_URL.",
            error_code=error_code,
            error_message=error_message,
            success=success,
        )

    def run_analyst(
        self,
        *,
        role: Literal["bull", "bear", "skeptic"],
        bundle: EvidenceBundle,
        growth: GrowthCalculationResult,
    ) -> AnalystArgument:
        self._ensure_authorized(bundle)
        system_prompt = (
            f"You are the {role} analyst in Sentra Council. Use ONLY the provided evidence bundle "
            "and deterministic growth receipt. Return valid JSON matching AnalystArgument without private reasoning."
        )
        payload = {
            "role": role,
            "question": bundle.question,
            "growth": growth.model_dump(mode="json"),
            "facts": [f.model_dump(mode="json") for f in bundle.facts],
            "passages": [p.model_dump(mode="json") for p in bundle.ranked_passages],
        }
        raw = self._chat_json(system_prompt=system_prompt, user_payload=payload)
        raw["role"] = role
        try:
            return AnalystArgument.model_validate(raw)
        except Exception as exc:
            raise UnavailableModelProviderError(
                error_code="model_schema_violation",
                message=f"Model output failed AnalystArgument validation: {exc}",
                status_code=502,
            ) from exc

    def run_judge(
        self,
        *,
        bundle: EvidenceBundle,
        growth: GrowthCalculationResult,
        arguments: list[AnalystArgument],
        revision: int,
        revision_feedback: list[str] | None,
    ) -> JudgeSynthesis:
        self._ensure_authorized(bundle)
        system_prompt = (
            "You are the Judge in Sentra Council. Synthesize Bull, Bear, and Skeptic arguments. "
            "Return valid JSON matching JudgeSynthesis with grounded proposed_claims and open_questions."
        )
        payload = {
            "question": bundle.question,
            "company_id": bundle.company_id,
            "as_of": bundle.as_of,
            "cutoff_mode": bundle.cutoff_mode,
            "growth": growth.model_dump(mode="json"),
            "facts": [f.model_dump(mode="json") for f in bundle.facts],
            "passages": [p.model_dump(mode="json") for p in bundle.ranked_passages],
            "arguments": [a.model_dump(mode="json") for a in arguments],
            "revision": revision,
            "revision_feedback": revision_feedback or [],
        }
        raw = self._chat_json(system_prompt=system_prompt, user_payload=payload)
        try:
            return JudgeSynthesis.model_validate(raw)
        except Exception as exc:
            raise UnavailableModelProviderError(
                error_code="model_schema_violation",
                message=f"Model output failed JudgeSynthesis validation: {exc}",
                status_code=502,
            ) from exc
