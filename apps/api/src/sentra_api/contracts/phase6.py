"""Typed contracts for extended Quant receipts, Price ingestion, Forecast, and Risk."""

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from sentra_api.contracts.atlas import CutoffMode, PermissionMatrix, ReportingScope
from sentra_api.contracts.phase5 import GrowthCalculationResult


class PriceObservationInput(BaseModel):
    trade_date: date
    close_price: Decimal
    adjusted_close: Decimal | None = None

    @field_validator("close_price", "adjusted_close")
    @classmethod
    def _finite_price(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and not value.is_finite():
            raise ValueError("Price value must be finite")
        return value


class PriceSeriesImportRequest(BaseModel):
    """Authorized dated price series import with explicit license and provenance."""

    company_id: str
    currency: str = "INR"
    provider: str
    usage_basis: str
    attribution: str
    is_synthetic: bool = False
    published_at: datetime | None = None
    observed_at: datetime | None = None
    permissions: PermissionMatrix
    observations: list[PriceObservationInput] = Field(min_length=1)

    @field_validator("published_at", "observed_at")
    @classmethod
    def _require_tz(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("timestamp must include timezone information")
        return value

    @field_validator("company_id", "provider", "usage_basis", "attribution")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("field must not be empty")
        return cleaned


class PriceObservation(BaseModel):
    observation_id: str
    company_id: str
    trade_date: date
    close_price: Decimal
    adjusted_close: Decimal
    currency: str
    provider: str
    usage_basis: str
    attribution: str
    is_synthetic: bool
    published_at: datetime
    observed_at: datetime


class PriceSeriesImportResponse(BaseModel):
    company_id: str
    imported_count: int
    total_observations: int
    is_synthetic: bool


class MarginReceipt(BaseModel):
    status: Literal["computed", "unavailable"]
    formula_version: str
    margin_type: Literal["gross_margin", "operating_margin", "net_margin"]
    period_label: str | None = None
    numerator_fact_id: str | None = None
    denominator_fact_id: str | None = None
    numerator_value: Decimal | None = None
    denominator_value: Decimal | None = None
    margin_pct: Decimal | None = None
    unavailable_reason: str | None = None


class PriceReturnReceipt(BaseModel):
    status: Literal["computed", "unavailable"]
    formula_version: str = "simple_return_v1"
    start_date: date | None = None
    end_date: date | None = None
    start_price: Decimal | None = None
    end_price: Decimal | None = None
    total_return_pct: Decimal | None = None
    observations_count: int = 0
    missing_day_gaps: int = 0
    unavailable_reason: str | None = None


class VolatilityReceipt(BaseModel):
    status: Literal["computed", "unavailable"]
    formula_version: str = "annualized_volatility_v1"
    observations_count: int = 0
    returns_count: int = 0
    annualization_factor: int = 252
    daily_volatility_pct: Decimal | None = None
    annualized_volatility_pct: Decimal | None = None
    unavailable_reason: str | None = None


class DrawdownReceipt(BaseModel):
    status: Literal["computed", "unavailable"]
    formula_version: str = "max_drawdown_v1"
    peak_date: date | None = None
    peak_price: Decimal | None = None
    trough_date: date | None = None
    trough_price: Decimal | None = None
    max_drawdown_pct: Decimal | None = None
    unavailable_reason: str | None = None


class QuantReceiptSuiteRequest(BaseModel):
    company_id: str
    as_of: str | None = None
    cutoff_mode: CutoffMode = "replay"
    reporting_scope: ReportingScope = "Consolidated"
    max_allowed_price_gap_days: int = Field(default=7, ge=1, le=30)


class QuantReceiptSuiteResponse(BaseModel):
    company_id: str
    as_of: str | None
    reporting_scope: ReportingScope
    revenue_growth: GrowthCalculationResult
    net_profit_growth: GrowthCalculationResult
    margins: list[MarginReceipt]
    price_return: PriceReturnReceipt
    volatility: VolatilityReceipt
    max_drawdown: DrawdownReceipt


class ForecastEventSpec(BaseModel):
    """Pre-defined event, horizon, and eligibility criteria set before model fitting."""

    event_id: str = "positive_forward_return"
    horizon_steps: int = Field(default=5, ge=1, le=60)
    lookback_steps: int = Field(default=5, ge=2, le=30)
    threshold_return: Decimal = Decimal("0")
    min_train_samples: int = Field(default=15, ge=5)
    min_calibration_samples: int = Field(default=6, ge=3)
    min_eval_samples: int = Field(default=6, ge=3)
    abstention_margin: float = Field(default=0.0, ge=0.0, le=0.45)


class ForecastEvaluateRequest(BaseModel):
    company_id: str
    as_of: str | None = None
    cutoff_mode: CutoffMode = "replay"
    n_folds: int = Field(default=3, ge=1, le=10)
    spec: ForecastEventSpec = Field(default_factory=ForecastEventSpec)


class CalibrationBin(BaseModel):
    bin_label: str
    count: int
    avg_predicted_prob: float
    empirical_frequency: float


class ModelEvaluationSummary(BaseModel):
    model_name: str
    total_eval_samples: int
    covered_samples: int
    abstentions_count: int
    coverage: float
    brier_score: float | None
    calibration_bins: list[CalibrationBin] = Field(default_factory=list)


class FoldSummary(BaseModel):
    fold_index: int
    train_count: int
    purge_gap_steps: int
    calibration_count: int
    eval_count: int
    train_start_date: date
    train_end_date: date
    cal_start_date: date
    cal_end_date: date
    eval_start_date: date
    eval_end_date: date


class ForecastEvaluateResponse(BaseModel):
    status: Literal["completed", "abstained"]
    company_id: str
    as_of: str | None
    event_definition: str
    spec: ForecastEventSpec
    total_eligible_observations: int
    total_eligible_labels: int
    folds: list[FoldSummary] = Field(default_factory=list)
    baseline_model: ModelEvaluationSummary | None = None
    logistic_model: ModelEvaluationSummary | None = None
    latest_feature_date: date | None = None
    predicted_probability: float | None = None
    baseline_probability: float | None = None
    prediction_abstained: bool = True
    abstention_reason: str | None = None
    is_synthetic_data: bool = True


class PaperHolding(BaseModel):
    company_id: str
    label: str
    sector: str
    notional_inr: Decimal


class PaperPositionLimits(BaseModel):
    max_single_position_pct: Decimal = Decimal("25.00")
    max_sector_exposure_pct: Decimal = Decimal("40.00")
    max_gross_exposure_pct: Decimal = Decimal("100.00")
    min_cash_buffer_pct: Decimal = Decimal("0.00")
    max_holding_volatility_pct: Decimal | None = None


class StressScenarioSpec(BaseModel):
    scenario_id: str
    name: str
    market_shock_pct: Decimal
    sector_shocks_pct: dict[str, Decimal] = Field(default_factory=dict)
    company_shocks_pct: dict[str, Decimal] = Field(default_factory=dict)
    definition_note: str


class PaperRiskRequest(BaseModel):
    paper_simulation_only: Literal[True] = True
    as_of: str | None = None
    cutoff_mode: CutoffMode = "replay"
    total_capital_inr: Decimal
    holdings: list[PaperHolding]
    limits: PaperPositionLimits = Field(default_factory=PaperPositionLimits)
    scenario: StressScenarioSpec


class ConstraintViolation(BaseModel):
    rule: str
    target: str
    actual_value: Decimal
    limit_value: Decimal
    detail: str


class HoldingStressResult(BaseModel):
    company_id: str
    label: str
    sector: str
    notional_inr: Decimal
    weight_pct: Decimal
    applied_shock_pct: Decimal
    stressed_pnl_inr: Decimal
    stressed_value_inr: Decimal
    historical_volatility_pct: Decimal | None = None
    volatility_status: str = "not_requested"


class PaperRiskResponse(BaseModel):
    mode: Literal["PAPER SIMULATION"] = "PAPER SIMULATION"
    status: Literal["computed", "unavailable"]
    scenario_id: str
    scenario_name: str
    as_of: str | None
    total_capital_inr: Decimal
    gross_exposure_inr: Decimal | None = None
    gross_exposure_pct: Decimal | None = None
    cash_buffer_pct: Decimal | None = None
    sector_exposures_pct: dict[str, Decimal] = Field(default_factory=dict)
    violations: list[ConstraintViolation] = Field(default_factory=list)
    holding_results: list[HoldingStressResult] = Field(default_factory=list)
    total_stressed_pnl_inr: Decimal | None = None
    portfolio_stressed_return_pct: Decimal | None = None
    unavailable_reason: str | None = None
