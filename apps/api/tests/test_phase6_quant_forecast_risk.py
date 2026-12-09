"""Tests for Phase 6 Quant receipts, Forecast calibration/abstention, and Paper Risk."""

import json
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient


def _import_prices(
    client: TestClient,
    company_id: str,
    observations: list[dict[str, str]],
    *,
    observed_at: str = "2026-05-21T09:00:00+05:30",
) -> None:
    resp = client.post(
        "/api/prices/import",
        json={
            "company_id": company_id,
            "currency": "INR",
            "provider": "Synthetic Price Feed",
            "usage_basis": "Project-authored synthetic prices (DEMO DATA)",
            "attribution": "Sentra synthetic price fixture",
            "is_synthetic": True,
            "observed_at": observed_at,
            "permissions": {
                "retrieval": "allowed",
                "retention": "allowed",
                "excerpt_display": "allowed",
                "model_processing": "allowed",
                "public_export": "allowed",
            },
            "observations": observations,
        },
    )
    assert resp.status_code == 201, resp.text


def _import_filing(
    client: TestClient,
    fixtures_dir: Path,
    *,
    doc_id: str,
    html: str,
    company_id: str = "company-a-synthetic",
) -> None:
    manifest: dict[str, Any] = json.loads(
        (fixtures_dir / "manifest.json").read_text(encoding="utf-8")
    )
    manifest["document_id"] = doc_id
    manifest["issuer"]["company_id"] = company_id
    manifest["hand_checked_expectations"] = []
    resp = client.post(
        "/api/imports",
        json={"manifest": manifest, "media_type": "text/html", "content_utf8": html},
    )
    assert resp.status_code in (200, 201), resp.text


def test_hand_worked_quant_receipts_and_edge_cases(
    client: TestClient,
    fixtures_dir: Path,
) -> None:
    # 1. Hand-worked filing with growth + gross/operating/net margins
    html = """<!DOCTYPE html><html><body><section data-page="1">
      <h1>Consolidated Results</h1>
      <table data-table="1" data-unit="₹ crore">
        <tr><th>Particulars</th><th>FY25</th><th>FY26</th></tr>
        <tr><td>Revenue</td><td>1,000</td><td>1,200</td></tr>
        <tr><td>Gross profit</td><td>350</td><td>450</td></tr>
        <tr><td>Operating profit</td><td>180</td><td>240</td></tr>
        <tr><td>Net profit</td><td>120</td><td>180</td></tr>
      </table>
    </section></body></html>"""
    _import_filing(client, fixtures_dir, doc_id="quant-full", html=html)

    # Hand-worked 5-day price series: [100, 110, 88, 132, 99]
    # Total return: (99 - 100) / 100 = -1.00%
    # Daily returns: [0.10, -0.20, 0.50, -0.25]; sample std = 34.49%; ann vol = 547.52%
    # Max drawdown: peak 132 -> trough 99 = -25.00%
    prices = [
        {"trade_date": "2026-05-01", "close_price": "100"},
        {"trade_date": "2026-05-04", "close_price": "110"},
        {"trade_date": "2026-05-05", "close_price": "88"},
        {"trade_date": "2026-05-06", "close_price": "132"},
        {"trade_date": "2026-05-07", "close_price": "99"},
    ]
    _import_prices(client, "company-a-synthetic", prices)

    suite = client.post(
        "/api/quant/receipts",
        json={
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-21",
            "reporting_scope": "Consolidated",
        },
    )
    assert suite.status_code == 200
    body = suite.json()
    assert body["revenue_growth"]["status"] == "computed"
    assert body["revenue_growth"]["percentage_change"] == "20.00"
    assert body["net_profit_growth"]["percentage_change"] == "50.00"

    margins = {m["margin_type"]: m for m in body["margins"]}
    assert margins["gross_margin"]["margin_pct"] == "37.50"
    assert margins["operating_margin"]["margin_pct"] == "20.00"
    assert margins["net_margin"]["margin_pct"] == "15.00"

    assert body["price_return"]["total_return_pct"] == "-1.00"
    assert body["volatility"]["daily_volatility_pct"] == "34.49"
    expected_ann = f"{round(0.3449033681 * math.sqrt(252) * 100, 2):.2f}"
    assert body["volatility"]["annualized_volatility_pct"] == expected_ann
    assert body["max_drawdown"]["max_drawdown_pct"] == "-25.00"
    assert body["max_drawdown"]["peak_price"] == "132"
    assert body["max_drawdown"]["trough_price"] == "99"

    # 2. Zero denominator (revenue=0) & zero price handling
    zero_html = """<!DOCTYPE html><html><body><section data-page="1">
      <h1>Zero Revenue Case</h1>
      <table data-table="1" data-unit="₹ crore">
        <tr><th>Particulars</th><th>FY25</th><th>FY26</th></tr>
        <tr><td>Revenue</td><td>0</td><td>0</td></tr>
        <tr><td>Net profit</td><td>10</td><td>20</td></tr>
      </table>
    </section></body></html>"""
    _import_filing(
        client,
        fixtures_dir,
        doc_id="zero-rev-doc",
        html=zero_html,
        company_id="company-zero",
    )
    _import_prices(
        client,
        "company-zero",
        [
            {"trade_date": "2026-05-01", "close_price": "0"},
            {"trade_date": "2026-05-04", "close_price": "100"},
            {"trade_date": "2026-05-05", "close_price": "105"},
        ],
    )
    zero_suite = client.post(
        "/api/quant/receipts",
        json={"company_id": "company-zero", "as_of": "2026-05-21"},
    ).json()
    assert zero_suite["revenue_growth"]["status"] == "unavailable"
    assert "zero" in zero_suite["revenue_growth"]["unavailable_reason"].lower()
    assert zero_suite["margins"][2]["status"] == "unavailable"
    assert "zero" in zero_suite["margins"][2]["unavailable_reason"].lower()
    assert zero_suite["price_return"]["status"] == "unavailable"
    assert zero_suite["volatility"]["status"] == "unavailable"
    assert zero_suite["max_drawdown"]["status"] == "unavailable"

    # 3. Missing price gap & inconsistent periods (9M vs 12M)
    gap_prices = [
        {"trade_date": "2026-04-01", "close_price": "100"},
        {"trade_date": "2026-04-20", "close_price": "110"},  # 19-day missing gap (> 7)
        {"trade_date": "2026-04-21", "close_price": "112"},
    ]
    _import_prices(client, "company-gap", gap_prices)

    # Custom manifest with inconsistent period durations (9M vs 12M)
    inc_manifest: dict[str, Any] = json.loads(
        (fixtures_dir / "manifest.json").read_text(encoding="utf-8")
    )
    inc_manifest["document_id"] = "inconsistent-periods"
    inc_manifest["issuer"]["company_id"] = "company-gap"
    inc_manifest["hand_checked_expectations"] = []
    inc_manifest["period_definitions"] = {
        "9M FY25": {
            "period_label": "9M FY25",
            "period_start": "2024-04-01",
            "period_end": "2024-12-31",
        },
        "FY26": {
            "period_label": "FY26",
            "period_start": "2025-04-01",
            "period_end": "2026-03-31",
        },
    }
    inc_html = """<!DOCTYPE html><html><body><section data-page="1">
      <h1>Mixed Periods</h1>
      <table data-table="1" data-unit="₹ crore">
        <tr><th>Particulars</th><th>9M FY25</th><th>FY26</th></tr>
        <tr><td>Revenue</td><td>750</td><td>1,200</td></tr>
      </table>
    </section></body></html>"""
    assert (
        client.post(
            "/api/imports",
            json={"manifest": inc_manifest, "media_type": "text/html", "content_utf8": inc_html},
        ).status_code
        == 201
    )

    gap_suite = client.post(
        "/api/quant/receipts",
        json={"company_id": "company-gap", "as_of": "2026-05-21", "max_allowed_price_gap_days": 7},
    ).json()
    assert gap_suite["revenue_growth"]["status"] == "unavailable"
    assert "inconsistent" in gap_suite["revenue_growth"]["unavailable_reason"].lower()
    assert gap_suite["price_return"]["status"] == "unavailable"
    assert gap_suite["price_return"]["missing_day_gaps"] == 1


def test_forecast_chronological_folds_purge_gaps_calibration_and_abstention(
    client: TestClient,
) -> None:
    # Generate 110 synthetic observations with cyclical up/down 5-day regimes
    start = date(2026, 1, 1)
    obs: list[dict[str, str]] = []
    price = 100.0
    for i in range(110):
        d = start + timedelta(days=i)
        step_ret = 0.018 * math.sin(i / 5.0)
        if i > 0:
            price = round(price * (1.0 + step_ret), 2)
        obs.append({"trade_date": d.isoformat(), "close_price": f"{price:.2f}"})

    _import_prices(
        client,
        "company-fc",
        obs,
        observed_at="2026-04-25T17:00:00+05:30",
    )

    # 1. Insufficient history abstains cleanly
    abstained = client.post(
        "/api/forecast/evaluate",
        json={
            "company_id": "company-fc",
            "as_of": "2026-01-25",
            "n_folds": 2,
        },
    ).json()
    assert abstained["status"] == "abstained"
    assert abstained["prediction_abstained"] is True
    assert "insufficient" in abstained["abstention_reason"].lower()

    # 2. Full history runs chronological folds with horizon-aware purge gap & disjoint calibration
    res = client.post(
        "/api/forecast/evaluate",
        json={
            "company_id": "company-fc",
            "as_of": "2026-04-25",
            "n_folds": 3,
            "spec": {
                "event_id": "positive_5d_return",
                "horizon_steps": 5,
                "lookback_steps": 5,
                "threshold_return": "0",
                "min_train_samples": 20,
                "min_calibration_samples": 10,
                "min_eval_samples": 10,
                "abstention_margin": 0.0,
            },
        },
    ).json()
    assert res["status"] == "completed"
    assert len(res["folds"]) >= 2
    assert len(res["logistic_model"]["calibration_bins"]) >= 2
    for f in res["folds"]:
        assert f["purge_gap_steps"] == 5
        assert f["train_end_date"] < f["cal_start_date"]
        assert f["cal_end_date"] < f["eval_start_date"]
        assert (date.fromisoformat(f["cal_start_date"]) - date.fromisoformat(f["train_end_date"])).days > 5
        assert (date.fromisoformat(f["eval_start_date"]) - date.fromisoformat(f["cal_end_date"])).days > 5

    base = res["baseline_model"]
    logit = res["logistic_model"]
    assert 0.0 <= base["brier_score"] <= 1.0
    assert 0.0 <= logit["brier_score"] <= 1.0
    assert logit["coverage"] == 1.0
    assert logit["abstentions_count"] == 0
    assert logit["total_eval_samples"] == base["total_eval_samples"]
    assert 0.0 <= res["predicted_probability"] <= 1.0

    # 3. High abstention margin abstains uncertain predictions and lowers coverage cleanly
    strict_abstain = client.post(
        "/api/forecast/evaluate",
        json={
            "company_id": "company-fc",
            "as_of": "2026-04-25",
            "n_folds": 2,
            "spec": {
                "event_id": "positive_5d_return",
                "horizon_steps": 5,
                "lookback_steps": 5,
                "threshold_return": "0",
                "min_train_samples": 20,
                "min_calibration_samples": 10,
                "min_eval_samples": 10,
                "abstention_margin": 0.44,
            },
        },
    ).json()
    assert strict_abstain["logistic_model"]["abstentions_count"] > 0
    assert strict_abstain["logistic_model"]["coverage"] < 1.0


def test_paper_risk_limits_stress_scenario_and_zero_capital(client: TestClient) -> None:
    _import_prices(
        client,
        "company-a-synthetic",
        [
            {"trade_date": "2026-05-01", "close_price": "100"},
            {"trade_date": "2026-05-04", "close_price": "110"},
            {"trade_date": "2026-05-05", "close_price": "88"},
        ],
    )

    payload = {
        "paper_simulation_only": True,
        "as_of": "2026-05-21",
        "total_capital_inr": "1000000",
        "holdings": [
            {
                "company_id": "company-a-synthetic",
                "label": "Company A",
                "sector": "IT",
                "notional_inr": "400000",
            },
            {
                "company_id": "company-b-synthetic",
                "label": "Company B",
                "sector": "Financials",
                "notional_inr": "300000",
            },
            {
                "company_id": "company-c-synthetic",
                "label": "Company C",
                "sector": "FMCG",
                "notional_inr": "200000",
            },
        ],
        "limits": {
            "max_single_position_pct": "25.00",
            "max_sector_exposure_pct": "35.00",
            "max_gross_exposure_pct": "100.00",
            "min_cash_buffer_pct": "5.00",
            "max_holding_volatility_pct": "50.00",
        },
        "scenario": {
            "scenario_id": "it-downturn-20",
            "name": "IT 20% and broad market 10% drawdown",
            "market_shock_pct": "-10.00",
            "sector_shocks_pct": {"IT": "-20.00"},
            "definition_note": "Deterministic shock: IT -20%, all other sectors -10%.",
        },
    }

    r1 = client.post("/api/risk/simulate", json=payload)
    assert r1.status_code == 200
    body = r1.json()
    assert body["mode"] == "PAPER SIMULATION"
    assert body["status"] == "computed"
    assert body["gross_exposure_pct"] == "90.00"
    assert body["cash_buffer_pct"] == "10.00"
    assert body["total_stressed_pnl_inr"] == "-130000.00"
    assert body["portfolio_stressed_return_pct"] == "-13.00"

    rules = {(v["rule"], v["target"]) for v in body["violations"]}
    assert ("max_single_position_pct", "company-a-synthetic") in rules
    assert ("max_single_position_pct", "company-b-synthetic") in rules
    assert ("max_sector_exposure_pct", "IT") in rules
    assert ("max_holding_volatility_pct", "company-a-synthetic") in rules

    # Missing price history on Company B surfaced explicitly without fabricating volatility
    by_id = {h["company_id"]: h for h in body["holding_results"]}
    assert by_id["company-b-synthetic"]["historical_volatility_pct"] is None
    assert "unavailable" in by_id["company-b-synthetic"]["volatility_status"]

    # Reproducibility check
    r2 = client.post("/api/risk/simulate", json=payload).json()
    assert r2["total_stressed_pnl_inr"] == body["total_stressed_pnl_inr"]
    assert r2["violations"] == body["violations"]

    # Zero capital denominator rejected cleanly with 422
    bad_cap = dict(payload)
    bad_cap["total_capital_inr"] = "0"
    z_resp = client.post("/api/risk/simulate", json=bad_cap)
    assert z_resp.status_code == 422
    assert z_resp.json()["status"] == "unavailable"
