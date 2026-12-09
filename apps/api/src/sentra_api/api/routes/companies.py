"""Company registry and filing coverage endpoints."""

from fastapi import APIRouter, HTTPException, status

from sentra_api.api.deps import ServicesDep
from sentra_api.contracts.api import CompanyDetailResponse, CompanyListResponse

router = APIRouter(prefix="/api/companies", tags=["companies"])


@router.get("", response_model=CompanyListResponse)
def list_companies(services: ServicesDep) -> CompanyListResponse:
    return CompanyListResponse(companies=services.repo.list_companies())


@router.get("/{company_id}", response_model=CompanyDetailResponse)
def get_company(company_id: str, services: ServicesDep) -> CompanyDetailResponse:
    detail = services.repo.get_company_detail(company_id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Company {company_id!r} not found",
        )
    return detail
