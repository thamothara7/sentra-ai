"""External parsed cells remain candidates until explicitly checked."""

import json
from pathlib import Path

from fastapi.testclient import TestClient


def test_external_fact_gate_and_row_units_through_research_routes(
    client: TestClient,
    fixtures_dir: Path,
) -> None:
    manifest = json.loads((fixtures_dir / "manifest.json").read_text())
    manifest.update(
        document_id="simulated-external-mixed-units",
        title="Project-authored simulation of an external statement",
        provider="Project-authored external-source simulation",
        usage_basis="Project-authored test bytes only",
        attribution="Sentra test fixture",
        is_synthetic=False,  # Exercise the external-source policy in an isolated test.
        source_trust_tier="primary_filing",
        hand_checked_expectations=[
            {
                "metric_key": "revenue",
                "period_label": period,
                "expected_value_decimal": value,
                "expected_currency": "INR",
                "expected_unit_scale": "crore",
                "expected_page": 1,
                "expected_table": 1,
                "expected_row_contains": "Revenue",
                "expected_column_contains": period,
            }
            for period, value in (("FY25", "1000"), ("FY26", "1200"))
        ]
        + [
            {
                "metric_key": "earnings_per_share",
                "period_label": "FY26",
                "expected_value_decimal": "6",
                "expected_currency": "INR",
                "expected_unit_scale": "per_share",
                "expected_page": 1,
                "expected_table": 1,
                "expected_row_contains": "Earnings per share",
                "expected_column_contains": "FY26",
            }
        ],
    )
    html = """<html><body><section data-page="1">
      <p>Revenue was 1,200 in FY26.</p>
      <table data-table="1" data-unit="₹ crore">
        <tr><th>Particulars</th><th>FY25</th><th>FY26</th></tr>
        <tr><td>Revenue</td><td>1,000</td><td>1,200</td></tr>
        <tr><td>Earnings per share</td><td>5</td><td>6</td></tr>
        <tr><td>Weighted average number of equity shares</td><td>100</td><td>100</td></tr>
        <tr><td>Net margin (%)</td><td>20%</td><td>22%</td></tr>
        <tr><td>Debt equity ratio (times)</td><td>1.2</td><td>1.1</td></tr>
      </table>
    </section></body></html>"""
    imported = client.post(
        "/api/imports",
        json={"manifest": manifest, "media_type": "text/html", "content_utf8": html},
    )
    assert imported.status_code == 201, imported.text
    body = imported.json()
    assert body["facts_count"] == 10
    assert body["hand_checked_facts_count"] == 3

    missing_unit_manifest = {**manifest, "document_id": "simulated-external-missing-unit"}
    missing_unit_manifest["hand_checked_expectations"] = [
        {k: v for k, v in manifest["hand_checked_expectations"][0].items() if k != "expected_unit_scale"}
    ]
    assert client.post(
        "/api/imports",
        json={"manifest": missing_unit_manifest, "media_type": "text/html", "content_utf8": html},
    ).status_code == 422

    missing_locator_manifest = {**manifest, "document_id": "simulated-external-missing-locator"}
    missing_locator_manifest["hand_checked_expectations"] = [
        {k: v for k, v in manifest["hand_checked_expectations"][0].items() if k != "expected_column_contains"}
    ]
    assert client.post(
        "/api/imports",
        json={"manifest": missing_locator_manifest, "media_type": "text/html", "content_utf8": html},
    ).status_code == 422

    wrong_unit_manifest = {**manifest, "document_id": "simulated-external-wrong-unit"}
    wrong_unit_manifest["hand_checked_expectations"] = [
        {**manifest["hand_checked_expectations"][2], "expected_unit_scale": "crore"}
    ]
    wrong_unit = client.post(
        "/api/imports",
        json={"manifest": wrong_unit_manifest, "media_type": "text/html", "content_utf8": html},
    )
    assert wrong_unit.status_code == 422
    assert "unit mismatch" in wrong_unit.text.lower()
    facts = body["facts"]
    eps = [fact for fact in facts if fact["metric_key"] == "earnings_per_share"]
    assert {(fact["currency"], fact["unit_scale"]) for fact in eps} == {("INR", "per_share")}
    share_counts = [fact for fact in facts if fact["unit_scale"] == "shares"]
    assert len(share_counts) == 2
    assert all(fact["currency"] == "NONE" for fact in share_counts)
    assert len([fact for fact in facts if fact["unit_scale"] == "percent"]) == 2
    assert len([fact for fact in facts if fact["unit_scale"] == "times"]) == 2

    decisions = client.get("/api/shield/decisions").json()
    assert decisions[0]["decision"] == "eligible"
    bundle = client.post(
        "/api/lens/retrieve",
        json={
            "company_id": "company-a-synthetic",
            "question": "Revenue and earnings per share FY26",
            "as_of": "2026-05-21",
        },
    ).json()
    assert len(bundle["facts"]) == 3
    assert all(fact["is_hand_checked"] for fact in bundle["facts"])
    assert {fact["fact_id"] for fact in bundle["facts"]}.isdisjoint(
        {fact["fact_id"] for fact in share_counts}
    )

    checked_eps = next(fact for fact in eps if fact["period_label"] == "FY26")
    supported = client.post(
        "/api/verifier/verify",
        json={
            "candidate_id": "checked-eps",
            "claim_type": "factual_metric",
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-21",
            "statement": "Company A FY26 earnings per share were ₹6.",
            "cited_fact_ids": [checked_eps["fact_id"]],
            "claimed_entity": "Company A",
            "claimed_reporting_scope": "Consolidated",
            "claimed_periods": ["FY26"],
            "claimed_unit": "₹ per share",
            "claimed_value": "6",
        },
    ).json()
    assert supported["decision"]["status"] == "supported"

    unchecked_eps = next(fact for fact in eps if fact["period_label"] == "FY25")
    rejected = client.post(
        "/api/verifier/verify",
        json={
            "candidate_id": "unchecked-eps",
            "claim_type": "factual_metric",
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-21",
            "statement": "Company A FY25 earnings per share were ₹5.",
            "cited_fact_ids": [unchecked_eps["fact_id"]],
            "claimed_entity": "Company A",
            "claimed_reporting_scope": "Consolidated",
            "claimed_periods": ["FY25"],
            "claimed_unit": "₹ per share",
            "claimed_value": "5",
        },
    ).json()
    assert rejected["decision"]["status"] == "rejected"
    assert any(
        not check["passed"] and "unchecked extracted cell" in check["detail"]
        for check in rejected["decision"]["checks"]
        if check["check_name"] == "eligibility"
    )

    passage_id = bundle["ranked_passages"][0]["passage"]["passage_id"]
    passage_only = client.post(
        "/api/verifier/verify",
        json={
            "candidate_id": "numeric-passage-bypass",
            "claim_type": "narrative_disclosure",
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-21",
            "statement": "Company A revenue was 1,200 in FY26.",
            "cited_passage_ids": [passage_id],
            "claimed_entity": "Company A",
            "claimed_reporting_scope": "Consolidated",
            "claimed_periods": ["FY26"],
        },
    ).json()
    assert passage_only["decision"]["status"] == "rejected"
    assert any("checked structured facts" in reason for reason in passage_only["decision"]["failure_reasons"])

    # Candidate fact review: reject unit mismatch (422), then promote unchecked FY25 EPS via audit
    bad_review = client.post(
        f"/api/evidence/{unchecked_eps['fact_id']}/review",
        json={
            "review_outcome": "confirmed_checked",
            "expected_currency": "INR",
            "expected_unit_scale": "crore",
            "reviewed_by": "reviewer-a",
            "review_notes": "Wrong unit check",
        },
    )
    assert bad_review.status_code == 422

    promoted = client.post(
        f"/api/evidence/{unchecked_eps['fact_id']}/review",
        json={
            "review_outcome": "confirmed_checked",
            "expected_currency": "INR",
            "expected_unit_scale": "per_share",
            "reviewed_by": "reviewer-a",
            "review_notes": "Confirmed FY25 EPS against table row",
        },
    )
    assert promoted.status_code == 200
    assert promoted.json()["fact"]["is_hand_checked"] is True

    now_supported = client.post(
        "/api/verifier/verify",
        json={
            "candidate_id": "checked-eps-fy25-after-review",
            "claim_type": "factual_metric",
            "company_id": "company-a-synthetic",
            "as_of": "2026-05-21",
            "statement": "Company A FY25 earnings per share were ₹5.",
            "cited_fact_ids": [unchecked_eps["fact_id"]],
            "claimed_entity": "Company A",
            "claimed_reporting_scope": "Consolidated",
            "claimed_periods": ["FY25"],
            "claimed_unit": "₹ per share",
            "claimed_value": "5",
        },
    ).json()
    assert now_supported["decision"]["status"] == "supported"

    demoted = client.post(
        f"/api/evidence/{unchecked_eps['fact_id']}/review",
        json={
            "review_outcome": "rejected_candidate",
            "expected_currency": "INR",
            "expected_unit_scale": "per_share",
            "reviewed_by": "reviewer-a",
            "review_notes": "Reverted after audit check",
        },
    )
    assert demoted.status_code == 200
    assert demoted.json()["fact"]["is_hand_checked"] is False

    reviews = client.get("/api/evidence/reviews?company_id=company-a-synthetic").json()
    assert len(reviews) == 2
    assert reviews[0]["review_outcome"] == "rejected_candidate"
    assert reviews[1]["review_outcome"] == "confirmed_checked"
