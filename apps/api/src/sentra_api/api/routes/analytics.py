"""Endpoints for Prices, extended Quant receipts, Forecast evaluation, and Paper Risk."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Response, status

from sentra_api.api.deps import ServicesDep
from sentra_api.contracts.atlas import CutoffMode
from sentra_api.contracts.phase4 import LensQueryRequest
from sentra_api.contracts.phase6 import (
    ForecastEvaluateRequest,
    ForecastEvaluateResponse,
    PaperRiskRequest,
    PaperRiskResponse,
    PriceObservation,
    PriceSeriesImportRequest,
    PriceSeriesImportResponse,
    QuantReceiptSuiteRequest,
    QuantReceiptSuiteResponse,
)
from sentra_api.contracts.temporal import parse_as_of_cutoff
from sentra_api.quant.service import (
    compute_growth_receipt,
    compute_margin_receipt,
    compute_max_drawdown,
    compute_price_return,
    compute_volatility,
)

router = APIRouter(prefix="/api", tags=["analytics"])


@router.post("/prices/import", response_model=PriceSeriesImportResponse, status_code=status.HTTP_201_CREATED)
def import_price_series(
    payload: PriceSeriesImportRequest,
    services: ServicesDep,
) -> PriceSeriesImportResponse:
    try:
        imported, total = services.phase6_repo.save_price_series(payload)
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    return PriceSeriesImportResponse(
        company_id=payload.company_id,
        imported_count=imported,
        total_observations=total,
        is_synthetic=payload.is_synthetic,
    )


@router.get("/prices", response_model=list[PriceObservation])
def list_prices(
    company_id: str,
    services: ServicesDep,
    as_of: str | None = None,
    cutoff_mode: CutoffMode = "replay",
) -> list[PriceObservation]:
    cutoff = parse_as_of_cutoff(as_of)
    return services.phase6_repo.list_prices(
        company_id=company_id,
        cutoff=cutoff,
        cutoff_mode=cutoff_mode,
    )


@router.post("/quant/receipts", response_model=QuantReceiptSuiteResponse)
def compute_quant_receipts(
    payload: QuantReceiptSuiteRequest,
    services: ServicesDep,
) -> QuantReceiptSuiteResponse:
    cutoff = parse_as_of_cutoff(payload.as_of)
    bundle = services.lens.retrieve_bundle(
        LensQueryRequest(
            company_id=payload.company_id,
            question="financial statements growth margins",
            as_of=payload.as_of,
            cutoff_mode=payload.cutoff_mode,
            reporting_scope=payload.reporting_scope,
            limit=5,
        )
    )
    prices = services.phase6_repo.list_prices(
        company_id=payload.company_id,
        cutoff=cutoff,
        cutoff_mode=payload.cutoff_mode,
    )

    rev_growth = compute_growth_receipt(
        bundle.facts,
        reporting_scope=payload.reporting_scope,
        metric_key="revenue",
    )
    np_growth = compute_growth_receipt(
        bundle.facts,
        reporting_scope=payload.reporting_scope,
        metric_key="net_profit",
    )
    margin_types: tuple[Literal["gross_margin", "operating_margin", "net_margin"], ...] = (
        "gross_margin",
        "operating_margin",
        "net_margin",
    )
    margins = [
        compute_margin_receipt(
            bundle.facts,
            reporting_scope=payload.reporting_scope,
            margin_type=m_type,
        )
        for m_type in margin_types
    ]
    px_ret = compute_price_return(
        prices,
        max_allowed_gap_days=payload.max_allowed_price_gap_days,
    )
    vol = compute_volatility(
        prices,
        max_allowed_gap_days=payload.max_allowed_price_gap_days,
    )
    dd = compute_max_drawdown(
        prices,
        max_allowed_gap_days=payload.max_allowed_price_gap_days,
    )
    return QuantReceiptSuiteResponse(
        company_id=payload.company_id,
        as_of=payload.as_of,
        reporting_scope=payload.reporting_scope,
        revenue_growth=rev_growth,
        net_profit_growth=np_growth,
        margins=margins,
        price_return=px_ret,
        volatility=vol,
        max_drawdown=dd,
    )


@router.post("/forecast/evaluate", response_model=ForecastEvaluateResponse)
def evaluate_forecast(
    payload: ForecastEvaluateRequest,
    services: ServicesDep,
) -> ForecastEvaluateResponse:
    return services.forecast.evaluate(payload)


@router.post("/risk/simulate", response_model=PaperRiskResponse)
def simulate_paper_risk(
    payload: PaperRiskRequest,
    response: Response,
    services: ServicesDep,
) -> PaperRiskResponse:
    result = services.risk.simulate_paper_portfolio(payload)
    if result.status == "unavailable":
        response.status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    return result
