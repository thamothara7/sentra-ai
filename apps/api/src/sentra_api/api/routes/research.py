"""Research Council endpoints: runs, checkpoint resume, ordered SSE events, and reports."""

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from fastapi.responses import StreamingResponse

from sentra_api.api.deps import ServicesDep
from sentra_api.contracts.phase5 import (
    CreateResearchRunRequest,
    ResearchReportRecord,
    ResearchRunDetailResponse,
    ResearchRunListResponse,
)

router = APIRouter(prefix="/api/research", tags=["research"])


def _assign_run_status_code(detail: ResearchRunDetailResponse, response: Response) -> None:
    st = detail.run.status
    if st == "published":
        response.status_code = status.HTTP_201_CREATED
    elif st in {"paused", "running"}:
        response.status_code = status.HTTP_202_ACCEPTED
    elif st == "insufficient_evidence":
        response.status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    elif st == "failed":
        code = detail.run.error_code or ""
        if code in {"model_provider_unconfigured", "call_budget_exceeded"} or code.startswith(
            "model_http_5"
        ):
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        elif code == "model_timeout":
            response.status_code = status.HTTP_504_GATEWAY_TIMEOUT
        elif code in {"model_connection_error", "model_invalid_output", "model_schema_violation"} or code.startswith(
            "model_http_4"
        ):
            response.status_code = status.HTTP_502_BAD_GATEWAY
        elif code == "model_processing_not_permitted":
            response.status_code = status.HTTP_403_FORBIDDEN
        else:
            response.status_code = status.HTTP_422_UNPROCESSABLE_CONTENT


def _parse_last_event_id(raw: str | None) -> int:
    if raw is None:
        return 0
    cleaned = raw.strip()
    if not cleaned.isdigit():
        return 0
    return max(0, int(cleaned))


def _format_sse(*, event_id: int | str, event_name: str, data: dict[str, object]) -> str:
    return f"id: {event_id}\nevent: {event_name}\ndata: {json.dumps(data)}\n\n"


@router.post("/runs", response_model=ResearchRunDetailResponse)
def create_research_run(
    payload: CreateResearchRunRequest,
    response: Response,
    background_tasks: BackgroundTasks,
    services: ServicesDep,
) -> ResearchRunDetailResponse:
    if payload.async_execution:
        detail, checkpoint, should_execute = services.council.prepare_run(payload)
        if should_execute:
            background_tasks.add_task(
                services.council.execute_prepared,
                detail.run.run_id,
                payload,
                checkpoint,
            )
        _assign_run_status_code(detail, response)
        return detail

    detail = services.council.start_run(payload)
    _assign_run_status_code(detail, response)
    return detail


@router.post("/runs/{run_id}/resume", response_model=ResearchRunDetailResponse)
def resume_research_run(
    run_id: str,
    response: Response,
    background_tasks: BackgroundTasks,
    services: ServicesDep,
    async_execution: bool = Query(default=False),
) -> ResearchRunDetailResponse:
    if async_execution:
        detail, req, checkpoint, should_execute = services.council.prepare_resume(run_id)
        if should_execute and req is not None:
            background_tasks.add_task(
                services.council.execute_prepared,
                run_id,
                req,
                checkpoint,
            )
        _assign_run_status_code(detail, response)
        return detail

    detail = services.council.resume_run(run_id)
    _assign_run_status_code(detail, response)
    return detail


@router.get("/runs/{run_id}/events")
async def stream_run_events(
    run_id: str,
    request: Request,
    services: ServicesDep,
    after_sequence: int = Query(default=0, ge=0),
    poll_interval_ms: int = Query(default=100, ge=25, le=2000),
    max_wait_seconds: float = Query(default=30.0, ge=0.5, le=120.0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
) -> StreamingResponse:
    cursor = max(after_sequence, _parse_last_event_id(last_event_id))
    initial = services.phase5_repo.get_run_detail(run_id, after_sequence=cursor)
    if initial is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Research run {run_id!r} not found",
        )

    async def event_stream() -> AsyncIterator[str]:
        last_seq = cursor
        loop = asyncio.get_running_loop()
        deadline = loop.time() + max_wait_seconds
        first = True

        while True:
            detail = (
                initial
                if first
                else services.phase5_repo.get_run_detail(run_id, after_sequence=last_seq)
            )
            first = False
            if detail is None:
                break

            for ev in detail.events:
                payload: dict[str, object] = {
                    **ev.model_dump(mode="json"),
                    "run_status": detail.run.status,
                }
                last_seq = ev.sequence
                yield _format_sse(
                    event_id=ev.sequence,
                    event_name="run_event",
                    data=payload,
                )

            if detail.run.status != "running":
                yield _format_sse(
                    event_id=last_seq,
                    event_name="run_complete",
                    data={
                        "run_id": run_id,
                        "status": detail.run.status,
                        "report_id": detail.run.report_id,
                        "error_code": detail.run.error_code,
                        "error_message": detail.run.error_message,
                        "last_sequence": last_seq,
                    },
                )
                break

            if await request.is_disconnected():
                break

            if loop.time() >= deadline:
                yield _format_sse(
                    event_id=last_seq,
                    event_name="stream_timeout",
                    data={"run_id": run_id, "last_sequence": last_seq},
                )
                break

            await asyncio.sleep(poll_interval_ms / 1000.0)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/runs", response_model=ResearchRunListResponse)
def list_research_runs(
    services: ServicesDep,
    company_id: str | None = None,
) -> ResearchRunListResponse:
    return ResearchRunListResponse(runs=services.phase5_repo.list_runs(company_id=company_id))


@router.get("/runs/{run_id}", response_model=ResearchRunDetailResponse)
def get_research_run(
    run_id: str,
    services: ServicesDep,
    after_sequence: int = Query(default=0, ge=0),
) -> ResearchRunDetailResponse:
    detail = services.phase5_repo.get_run_detail(run_id, after_sequence=after_sequence)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Research run {run_id!r} not found",
        )
    return detail


@router.get("/reports/{report_id}", response_model=ResearchReportRecord)
def get_research_report(
    report_id: str,
    services: ServicesDep,
) -> ResearchReportRecord:
    report = services.phase5_repo.get_report(report_id)
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Research report {report_id!r} not found",
        )
    return report
