"""End-to-end Phase 5 tests for Council, Judge, Quant, checkpoints, and failure paths."""

import json
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
from fastapi.testclient import TestClient

from sentra_api.config import SentraSettings


def _import_synthetic(
    client: TestClient,
    fixtures_dir: Path,
    *,
    model_processing: str = "allowed",
    doc_id: str = "demo-a-results",
    html_override: str | None = None,
) -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads(
        (fixtures_dir / "manifest.json").read_text(encoding="utf-8")
    )
    manifest["document_id"] = doc_id
    manifest["permissions"]["model_processing"] = model_processing
    if html_override is not None:
        manifest["hand_checked_expectations"] = []
    html = html_override or (fixtures_dir / "filing.html").read_text(encoding="utf-8")
    resp = client.post(
        "/api/imports",
        json={"manifest": manifest, "media_type": "text/html", "content_utf8": html},
    )
    assert resp.status_code in (200, 201), resp.text
    out: dict[str, Any] = resp.json()
    return out


def test_end_to_end_council_report_and_idempotency(
    client: TestClient,
    fixtures_dir: Path,
) -> None:
    _import_synthetic(client, fixtures_dir)

    resp = client.post(
        "/api/research/runs",
        json={
            "company_id": "company-a-synthetic",
            "question": "How did revenue change, and did profitability improve?",
            "as_of": "2026-05-21",
            "cutoff_mode": "replay",
            "reporting_scope": "Consolidated",
            "provider_mode": "fixture_only",
            "idempotency_key": "council-run-1",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["run"]["status"] == "published"
    assert body["run"]["execution_mode"] == "fixture_only"
    assert body["growth_calculation"]["status"] == "computed"
    assert body["growth_calculation"]["percentage_change"] == "20.00"

    # Bull, Bear, Skeptic all received the bundle and cited real evidence IDs
    roles = {a["role"]: a for a in body["arguments"]}
    assert set(roles.keys()) == {"bull", "bear", "skeptic"}
    assert len(roles["bull"]["evidence_fact_ids"]) == 2
    assert len(roles["skeptic"]["evidence_fact_ids"]) == 2

    # Published report includes verified revenue claim, open profitability question, model metadata, snapshot
    report = body["report"]
    assert report["version"] == "v1"
    assert report["data_mode"] == "DEMO DATA"
    assert report["execution_mode"] == "fixture_only"
    assert report["model_metadata"]["provider_id"] == "deterministic-fixture"
    assert report["model_metadata"]["calls_used"] == 4
    assert report["model_metadata"]["revisions_used"] == 0
    assert len(report["accepted_claims"]) == 1
    assert report["accepted_claims"][0]["verification"]["status"] == "supported"
    assert len(report["open_questions"]) == 1
    assert report["open_questions"][0]["status"] == "insufficient_evidence"
    assert "profitability" in report["open_questions"][0]["question"].lower()

    # Ordered events sequence strictly increasing and supports incremental reconnect
    seqs = [e["sequence"] for e in body["events"]]
    assert seqs == list(range(1, len(seqs) + 1))
    assert body["events"][-1]["stage"] == "report_published"

    inc = client.get(
        f"/api/research/runs/{body['run']['run_id']}",
        params={"after_sequence": 4},
    ).json()
    assert all(e["sequence"] > 4 for e in inc["events"])

    # Direct report endpoint retrieves persisted report
    fetched_rpt = client.get(f"/api/research/reports/{report['report_id']}")
    assert fetched_rpt.status_code == 200
    assert fetched_rpt.json()["report_id"] == report["report_id"]

    # Idempotent replay returns same run & report without creating duplicate
    replay = client.post(
        "/api/research/runs",
        json={
            "company_id": "company-a-synthetic",
            "question": "How did revenue change, and did profitability improve?",
            "as_of": "2026-05-21",
            "cutoff_mode": "replay",
            "reporting_scope": "Consolidated",
            "provider_mode": "fixture_only",
            "idempotency_key": "council-run-1",
        },
    ).json()
    assert replay["run"]["run_id"] == body["run"]["run_id"]
    assert replay["report"]["report_id"] == report["report_id"]
    assert len(client.get("/api/research/runs").json()["runs"]) == 1


def test_checkpoint_stop_after_bull_and_resume_publishes_once(
    client: TestClient,
    fixtures_dir: Path,
) -> None:
    _import_synthetic(client, fixtures_dir)

    paused = client.post(
        "/api/research/runs",
        json={
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-21",
            "provider_mode": "fixture_only",
            "stop_after_stage": "bull",
        },
    )
    assert paused.status_code == 202
    p_body = paused.json()
    run_id = p_body["run"]["run_id"]
    assert p_body["run"]["status"] == "paused"
    assert p_body["report"] is None
    assert [a["role"] for a in p_body["arguments"]] == ["bull"]
    assert p_body["checkpoint_state"]["completed_steps"] == ["lens", "quant", "bull"]
    assert p_body["checkpoint_state"]["calls_used"] == 1

    resumed = client.post(f"/api/research/runs/{run_id}/resume")
    assert resumed.status_code == 201
    r_body = resumed.json()
    assert r_body["run"]["status"] == "published"
    assert [a["role"] for a in r_body["arguments"]] == ["bull", "bear", "skeptic"]
    assert r_body["model_metadata"]["calls_used"] == 4
    report_id = r_body["report"]["report_id"]

    # Resuming an already published run returns the exact single report without duplicating
    resumed_again = client.post(f"/api/research/runs/{run_id}/resume")
    assert resumed_again.status_code == 201
    assert resumed_again.json()["report"]["report_id"] == report_id


def test_insufficient_evidence_and_unavailable_model_fail_without_claiming_success(
    client: TestClient,
    fixtures_dir: Path,
) -> None:
    _import_synthetic(client, fixtures_dir)

    # 1. Cutoff before observed_at yields insufficient_evidence (HTTP 422, no report)
    no_ev = client.post(
        "/api/research/runs",
        json={
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-20",
            "provider_mode": "fixture_only",
        },
    )
    assert no_ev.status_code == 422
    no_ev_body = no_ev.json()
    assert no_ev_body["run"]["status"] == "insufficient_evidence"
    assert no_ev_body["report"] is None
    assert no_ev_body["events"][-1]["stage"] == "insufficient_evidence"

    # 2. Live model required when unconfigured fails explicitly with HTTP 503 and no report
    unconf = client.post(
        "/api/research/runs",
        json={
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-21",
            "provider_mode": "live_required",
        },
    )
    assert unconf.status_code == 503
    unconf_body = unconf.json()
    assert unconf_body["run"]["status"] == "failed"
    assert unconf_body["run"]["error_code"] == "model_provider_unconfigured"
    assert unconf_body["report"] is None


def test_live_model_adapter_revision_loop_permissions_and_secret_isolation(
    settings: SentraSettings,
    fixtures_dir: Path,
    client_factory: Callable[[Any, SentraSettings | None], TestClient],
) -> None:
    secret_key = "sk-sentra-secret-do-not-leak"
    live_settings = settings.model_copy(
        update={
            "model_provider": "openai-compatible",
            "model_base_url": "https://model.example.local/v1",
            "model_api_key": secret_key,
            "model_name": "test-judge-model",
        }
    )

    judge_calls = {"count": 0}

    def model_handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization") == f"Bearer {secret_key}"
        req_json = json.loads(request.content.decode("utf-8"))
        user_payload = json.loads(req_json["messages"][1]["content"])
        if "role" in user_payload:
            role = user_payload["role"]
            fact_ids = [f["fact_id"] for f in user_payload["facts"]]
            arg = {
                "role": role,
                "stance_summary": f"{role} checked revenue growth.",
                "argument": f"{role} reviewed cited facts {fact_ids}.",
                "assumptions": ["Consolidated scope"],
                "evidence_fact_ids": fact_ids,
                "evidence_passage_ids": [],
                "counterargument": "Profitability lacks expense disclosures.",
                "open_questions": ["Did profitability improve?"],
            }
            content = "<think>private chain of thought must be stripped</think>" + json.dumps(arg)
            return httpx.Response(
                200,
                json={"choices": [{"message": {"content": content}}]},
            )

        # Judge call: pass 0 emits an unsupported profitability claim; revision 1 fixes it
        judge_calls["count"] += 1
        fact_ids = [
            user_payload["growth"]["previous_fact_id"],
            user_payload["growth"]["current_fact_id"],
        ]
        rev_claim = {
            "claim_type": "growth_calculation",
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-21",
            "statement": "Company A consolidated revenue grew by 20% from 1,000 to 1,200 in FY25 and FY26.",
            "cited_fact_ids": fact_ids,
            "claimed_entity": "Company A",
            "claimed_reporting_scope": "Consolidated",
            "claimed_periods": ["FY25", "FY26"],
            "claimed_unit": "₹ crore",
            "claimed_value": "20",
            "formula_id": "pct_growth_v1",
        }
        if judge_calls["count"] == 1:
            bad_profit_claim = {
                "claim_type": "profitability_assessment",
                "company_id": "company-a-synthetic",
                "as_of": "2026-05-21",
                "statement": "Company A net profit improved by 25% in FY26.",
                "cited_fact_ids": [],
                "claimed_entity": "Company A",
                "claimed_reporting_scope": "Consolidated",
                "claimed_periods": ["FY26"],
            }
            synthesis = {
                "executive_summary": "Preliminary pass.",
                "disagreement_summary": "Bull and bear disagree on margin visibility.",
                "proposed_claims": [rev_claim, bad_profit_claim],
                "open_questions": [],
            }
        else:
            synthesis = {
                "executive_summary": "Revenue grew by 20%; profitability remains unresolved.",
                "disagreement_summary": "Bear notes missing expense figures.",
                "proposed_claims": [rev_claim],
                "open_questions": [
                    {
                        "question_id": "oq-profitability",
                        "question": "Did profitability improve?",
                        "status": "insufficient_evidence",
                        "reason": "Expense and margin cells are absent.",
                        "needed_evidence": "Consolidated operating expenses and net profit.",
                    }
                ],
            }
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(synthesis)}}]},
        )

    live_client = client_factory(model_handler, live_settings)
    _import_synthetic(live_client, fixtures_dir, model_processing="allowed")

    # Pass 0 fails Verifier -> triggers 1 bounded revision -> Verifier accepts revised claim
    res = live_client.post(
        "/api/research/runs",
        json={
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-21",
            "provider_mode": "live_required",
            "call_budget": 6,
        },
    )
    assert res.status_code == 201
    body = res.json()
    assert body["run"]["execution_mode"] == "authorized_live"
    assert body["model_metadata"]["revisions_used"] == 1
    assert body["model_metadata"]["calls_used"] == 5
    stages = [e["stage"] for e in body["events"]]
    assert "revision_requested" in stages
    assert "verifier_rechecked" in stages

    # Private <think> reasoning and secret API key must never appear in stored DB or API payloads
    raw_dump = json.dumps(body)
    assert secret_key not in raw_dump
    assert "private chain of thought" not in raw_dump
    conn = sqlite3.connect(live_settings.sqlite_path)
    db_text = " ".join(str(r) for r in conn.execute("SELECT output_json FROM council_outputs").fetchall())
    conn.close()
    assert secret_key not in db_text
    assert "private chain of thought" not in db_text

    # Document with model_processing='unknown' cannot be sent to external live model
    _import_synthetic(
        live_client,
        fixtures_dir,
        model_processing="unknown",
        doc_id="restricted-model-doc",
        html_override="""<!DOCTYPE html><html><body><section data-page="1">
          <h1>Restricted Model Doc</h1>
          <table data-table="1" data-unit="₹ crore">
            <tr><th>Particulars</th><th>FY25</th><th>FY26</th></tr>
            <tr><td>Revenue</td><td>500</td><td>600</td></tr>
          </table>
        </section></body></html>""",
    )
    blocked = live_client.post(
        "/api/research/runs",
        json={
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-21",
            "provider_mode": "live_required",
        },
    )
    assert blocked.status_code == 403
    assert blocked.json()["run"]["error_code"] == "model_processing_not_permitted"
    assert blocked.json()["report"] is None


def test_live_model_http_503_and_double_verification_failure_prevent_publish(
    settings: SentraSettings,
    fixtures_dir: Path,
    client_factory: Callable[[Any, SentraSettings | None], TestClient],
) -> None:
    live_settings = settings.model_copy(
        update={
            "model_provider": "openai-compatible",
            "model_base_url": "https://model.example.local/v1",
            "model_api_key": "sk-secret",
            "model_name": "test-model",
        }
    )

    def fail_503(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="Upstream model down")

    fail_client = client_factory(fail_503, live_settings)
    _import_synthetic(fail_client, fixtures_dir, model_processing="allowed")
    failed = fail_client.post(
        "/api/research/runs",
        json={
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-21",
            "provider_mode": "live_required",
        },
    )
    assert failed.status_code == 503
    assert failed.json()["run"]["status"] == "failed"
    assert failed.json()["report"] is None
    assert "sk-secret" not in failed.text

    # Always-failing Judge fails after max 1 revision without publishing
    def always_bad_judge(request: httpx.Request) -> httpx.Response:
        req_json = json.loads(request.content.decode("utf-8"))
        user_payload = json.loads(req_json["messages"][1]["content"])
        if "role" in user_payload:
            role = user_payload["role"]
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps(
                                    {
                                        "role": role,
                                        "stance_summary": "s",
                                        "argument": "a",
                                        "counterargument": "c",
                                    }
                                )
                            }
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "executive_summary": "Unsupported claim",
                                    "disagreement_summary": "None",
                                    "proposed_claims": [
                                        {
                                            "claim_type": "profitability_assessment",
                                            "company_id": "company-a-synthetic",
                                            "as_of": "2026-05-21",
                                            "statement": "Profitability jumped 50%.",
                                            "cited_fact_ids": [],
                                            "claimed_entity": "Company A",
                                            "claimed_reporting_scope": "Consolidated",
                                            "claimed_periods": ["FY26"],
                                        }
                                    ],
                                    "open_questions": [],
                                }
                            )
                        }
                    }
                ]
            },
        )

    bad_judge_client = client_factory(always_bad_judge, live_settings)
    _import_synthetic(bad_judge_client, fixtures_dir, model_processing="allowed")
    rejected_run = bad_judge_client.post(
        "/api/research/runs",
        json={
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-21",
            "provider_mode": "live_required",
            "call_budget": 6,
        },
    )
    assert rejected_run.status_code == 422
    rej_body = rejected_run.json()
    assert rej_body["run"]["status"] == "failed"
    assert rej_body["run"]["error_code"] == "verification_failed"
    assert rej_body["report"] is None
    assert rej_body["checkpoint_state"]["revisions_used"] == 1
