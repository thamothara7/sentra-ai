"""The published benchmark matches a rerun of its labelled API cases."""

from fastapi.testclient import TestClient

from sentra_api.api.app import create_app
from sentra_api.config import SentraSettings
from sentra_api.evaluation.sentrabench import evaluate


def test_sentrabench_cases_and_published_artifact(settings: SentraSettings) -> None:
    with TestClient(create_app(settings)) as client:
        results, metadata = evaluate(client)
        published = client.get("/api/evaluation/sentrabench")
    assert published.status_code == 200
    artifact = published.json()
    assert artifact["data_mode"] == "DEMO DATA"
    assert len(results) == artifact["case_count"]
    assert all(result.passed for result in results)
    assert [
        (item.case_id, item.expected, item.actual, item.expected_locator, item.observed_locator)
        for item in results
    ] == [
        (
            item["case_id"],
            item["expected"],
            item["actual"],
            item["expected_locator"],
            item["observed_locator"],
        )
        for item in artifact["cases"]
    ]
    assert metadata["execution_mode"] == "fixture_only"
