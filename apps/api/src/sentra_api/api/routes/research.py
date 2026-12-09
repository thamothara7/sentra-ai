"""Research Council endpoints: runs, checkpoint resume, ordered events, and reports."""

from fastapi import APIRouter, HTTPException, Query, Response, status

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
    elif st == "paused":
        response.status_code = status.HTTP_202_ACCEPTED
    elif st == "insufficient_evidence":
        response.status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    elif st == "failed":
        code = detail.run.error_code or ""
        if code in {
            "model_provider_unconfigured",
            "model_timeout",
            "model_connection_error",
            "call_budget_exceeded",
        } or code.startswith("model_http_"):
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        elif code == "model_processing_not_permitted":
            response.status_code = status.HTTP_403_FORBIDDEN
        else:
            response.status_code = status.HTTP_422_UNPROCESSABLE_CONTENT


@router.post("/runs", response_model=ResearchRunDetailResponse)
def create_research_run(
    payload: CreateResearchRunRequest,
    response: Response,
    services: ServicesDep,
) -> ResearchRunDetailResponse:
    detail = services.council.start_run(payload)
    _assign_run_status_code(detail, response)
    return detail


@router.post("/runs/{run_id}/resume", response_model=ResearchRunDetailResponse)
def resume_research_run(
    run_id: str,
    response: Response,
    services: ServicesDep,
) -> ResearchRunDetailResponse:
    detail = services.council.resume_run(run_id)
    _assign_run_status_code(detail, response)
    return detail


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
