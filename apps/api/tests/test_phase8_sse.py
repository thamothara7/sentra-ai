"""Phase 8 backend tests: SSE streaming, Last-Event-ID reconnect, async runs, and version ordering."""

import json
from pathlib import Path
from typing import Any, cast

from fastapi.testclient import TestClient


def _parse_sse_frames(body: str) -> list[dict[str, Any]]:
    frames: list[dict[str, Any]] = []
    for chunk in body.strip().split("\n\n"):
        if not chunk.strip():
            continue
        event_id = ""
        event_name = "message"
        data_lines: list[str] = []
        for line in chunk.splitlines():
            if line.startswith("id:"):
                event_id = line[3:].strip()
            elif line.startswith("event:"):
                event_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        frames.append(
            {
                "id": event_id,
                "event": event_name,
                "data": json.loads("\n".join(data_lines)),
            }
        )
    return frames


def _seed_company_a(client: TestClient, fixtures_dir: Path) -> dict[str, Any]:
    manifest = json.loads((fixtures_dir / "manifest.json").read_text())
    html = (fixtures_dir / "filing.html").read_text()
    res = client.post(
        "/api/imports",
        json={"manifest": manifest, "media_type": "text/html", "content_utf8": html},
    )
    assert res.status_code == 201, res.text
    return cast(dict[str, Any], manifest)


def test_sse_stream_and_last_event_id_reconnect(
    client: TestClient, fixtures_dir: Path
) -> None:
    manifest = _seed_company_a(client, fixtures_dir)

    start_res = client.post(
        "/api/research/runs",
        json={
            "company_id": manifest["issuer"]["company_id"],
            "as_of": "2026-05-21",
            "provider_mode": "fixture_only",
            "async_execution": True,
        },
    )
    assert start_res.status_code == 202, start_res.text
    run_id = start_res.json()["run"]["run_id"]

    full_sse = client.get(f"/api/research/runs/{run_id}/events")
    assert full_sse.status_code == 200
    assert full_sse.headers["content-type"].startswith("text/event-stream")
    frames = _parse_sse_frames(full_sse.text)
    run_events = [f for f in frames if f["event"] == "run_event"]
    complete_frames = [f for f in frames if f["event"] == "run_complete"]
    assert len(complete_frames) == 1
    assert complete_frames[0]["data"]["status"] == "published"
    report_id = complete_frames[0]["data"]["report_id"]
    assert report_id
    sequences = [int(f["id"]) for f in run_events]
    assert sequences == list(range(1, len(run_events) + 1))

    # Simulate a dropped SSE stream after sequence 3 and reconnect using Last-Event-ID
    resumed_sse = client.get(
        f"/api/research/runs/{run_id}/events",
        headers={"Last-Event-ID": "3"},
    )
    assert resumed_sse.status_code == 200
    resumed_frames = _parse_sse_frames(resumed_sse.text)
    resumed_events = [f for f in resumed_frames if f["event"] == "run_event"]
    assert [int(f["id"]) for f in resumed_events] == sequences[3:]
    assert resumed_frames[-1]["event"] == "run_complete"
    assert resumed_frames[-1]["data"]["report_id"] == report_id

    # Fetch durable final report after SSE completion
    durable = client.get(f"/api/research/reports/{report_id}")
    assert durable.status_code == 200
    assert durable.json()["growth_calculation"]["percentage_change"] == "20.00"


def test_sse_paused_checkpoint_and_async_resume_reconnect(
    client: TestClient, fixtures_dir: Path
) -> None:
    manifest = _seed_company_a(client, fixtures_dir)

    paused = client.post(
        "/api/research/runs",
        json={
            "company_id": manifest["issuer"]["company_id"],
            "as_of": "2026-05-21",
            "provider_mode": "fixture_only",
            "stop_after_stage": "bull",
        },
    )
    assert paused.status_code == 202
    run_id = paused.json()["run"]["run_id"]

    first_stream = _parse_sse_frames(client.get(f"/api/research/runs/{run_id}/events").text)
    assert first_stream[-1]["event"] == "run_complete"
    assert first_stream[-1]["data"]["status"] == "paused"
    last_seq = int(first_stream[-1]["data"]["last_sequence"])

    resumed = client.post(f"/api/research/runs/{run_id}/resume?async_execution=true")
    assert resumed.status_code == 202

    tail_stream = _parse_sse_frames(
        client.get(
            f"/api/research/runs/{run_id}/events",
            headers={"Last-Event-ID": str(last_seq)},
        ).text
    )
    tail_events = [f for f in tail_stream if f["event"] == "run_event"]
    assert all(int(f["id"]) > last_seq for f in tail_events)
    assert any(f["data"]["stage"] == "report_published" for f in tail_events)
    assert tail_stream[-1]["event"] == "run_complete"
    assert tail_stream[-1]["data"]["status"] == "published"


def test_lens_orders_latest_document_version_deterministically(
    client: TestClient, fixtures_dir: Path
) -> None:
    manifest = _seed_company_a(client, fixtures_dir)
    html = (fixtures_dir / "filing.html").read_text()

    corrected = dict(manifest)
    corrected.update(
        title="Amended FY26 results",
        published_at="2026-06-05T16:00:00+05:30",
        observed_at="2026-06-06T09:00:00+05:30",
    )
    corrected["hand_checked_expectations"] = [
        dict(manifest["hand_checked_expectations"][0]),
        {**manifest["hand_checked_expectations"][1], "expected_value_decimal": "1150"},
    ]
    res = client.post(
        "/api/imports",
        json={
            "manifest": corrected,
            "media_type": "text/html",
            "content_utf8": html.replace("1,200", "1,150"),
        },
    )
    assert res.status_code == 201

    run = client.post(
        "/api/research/runs",
        json={
            "company_id": manifest["issuer"]["company_id"],
            "as_of": "2026-06-06",
            "provider_mode": "fixture_only",
        },
    )
    assert run.status_code == 201, run.text
    assert run.json()["growth_calculation"]["current_value"] == "1150"
    assert run.json()["growth_calculation"]["percentage_change"] == "15.00"
