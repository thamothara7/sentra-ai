"""Deterministic financial and market-series receipt calculators."""

import math
from datetime import date
from decimal import Decimal
from typing import Literal

import numpy as np

from sentra_api.contracts.atlas import FinancialFact, ReportingScope
from sentra_api.contracts.phase5 import GrowthCalculationResult
from sentra_api.contracts.phase6 import (
    DrawdownReceipt,
    MarginReceipt,
    PriceObservation,
    PriceReturnReceipt,
    VolatilityReceipt,
)

_Q2 = Decimal("0.01")


def compute_growth_receipt(
    facts: list[FinancialFact],
    *,
    reporting_scope: ReportingScope,
    metric_key: str = "revenue",
) -> GrowthCalculationResult:
    """Compute exact Decimal percentage growth across two comparable periods."""
    matching = [
        f
        for f in facts
        if f.metric_key == metric_key and f.reporting_scope == reporting_scope
    ]
    if len(matching) < 2:
        return GrowthCalculationResult(
            status="unavailable",
            metric_key=metric_key,
            unavailable_reason=(
                f"Fewer than two {reporting_scope} {metric_key} facts available for growth comparison."
            ),
        )

    by_unit: dict[tuple[str, str], list[FinancialFact]] = {}
    for fact in matching:
        by_unit.setdefault((fact.currency, fact.unit_scale), []).append(fact)

    best_pair: tuple[FinancialFact, FinancialFact] | None = None
    inconsistent_duration_found = False

    for group in by_unit.values():
        ordered = sorted(group, key=lambda f: f.period_end)
        distinct_by_end: dict[date, FinancialFact] = {f.period_end: f for f in ordered}
        periods = [distinct_by_end[k] for k in sorted(distinct_by_end)]
        if len(periods) < 2:
            continue
        group_pair: tuple[FinancialFact, FinancialFact] | None = None
        for idx_curr in range(len(periods) - 1, 0, -1):
            curr = periods[idx_curr]
            for idx_prev in range(idx_curr - 1, -1, -1):
                prev = periods[idx_prev]
                if (prev.period_start is None) != (curr.period_start is None):
                    continue
                if prev.period_start and curr.period_start:
                    prev_days = (prev.period_end - prev.period_start).days
                    curr_days = (curr.period_end - curr.period_start).days
                    if abs(prev_days - curr_days) > 10:
                        inconsistent_duration_found = True
                        continue
                group_pair = (prev, curr)
                break
            if group_pair is not None:
                break
        if group_pair is None:
            continue
        if best_pair is None or group_pair[1].period_end > best_pair[1].period_end:
            best_pair = group_pair

    if best_pair is None:
        reason = (
            "Inconsistent reporting period durations across candidate facts (e.g. 9-month vs annual)."
            if inconsistent_duration_found
            else "Inconsistent units or insufficient comparable periods for growth comparison."
        )
        return GrowthCalculationResult(
            status="unavailable",
            metric_key=metric_key,
            unavailable_reason=reason,
        )

    prev, curr = best_pair
    if prev.value_decimal == Decimal("0"):
        return GrowthCalculationResult(
            status="unavailable",
            metric_key=metric_key,
            previous_fact_id=prev.fact_id,
            current_fact_id=curr.fact_id,
            previous_period=prev.period_label,
            current_period=curr.period_label,
            previous_value=prev.value_decimal,
            current_value=curr.value_decimal,
            unit=prev.display_unit,
            unavailable_reason="Previous period baseline is zero; percentage growth is undefined.",
        )

    pct = (
        ((curr.value_decimal - prev.value_decimal) / prev.value_decimal) * Decimal("100")
    ).quantize(_Q2)
    return GrowthCalculationResult(
        status="computed",
        metric_key=metric_key,
        previous_fact_id=prev.fact_id,
        current_fact_id=curr.fact_id,
        previous_period=prev.period_label,
        current_period=curr.period_label,
        previous_value=prev.value_decimal,
        current_value=curr.value_decimal,
        unit=prev.display_unit,
        percentage_change=pct,
    )


def compute_revenue_growth(
    facts: list[FinancialFact],
    *,
    reporting_scope: ReportingScope,
    metric_key: str = "revenue",
) -> GrowthCalculationResult:
    return compute_growth_receipt(
        facts,
        reporting_scope=reporting_scope,
        metric_key=metric_key,
    )


def compute_margin_receipt(
    facts: list[FinancialFact],
    *,
    reporting_scope: ReportingScope,
    margin_type: Literal["gross_margin", "operating_margin", "net_margin"],
) -> MarginReceipt:
    """Compute exact profit margin percentage over identical period, scope, and unit operands."""
    metric_map = {
        "gross_margin": ("gross_profit", "gross_margin_v1"),
        "operating_margin": ("operating_profit", "operating_margin_v1"),
        "net_margin": ("net_profit", "net_margin_v1"),
    }
    num_metric, formula_ver = metric_map[margin_type]

    revs = [
        f for f in facts if f.metric_key == "revenue" and f.reporting_scope == reporting_scope
    ]
    nums = [
        f for f in facts if f.metric_key == num_metric and f.reporting_scope == reporting_scope
    ]
    if not revs or not nums:
        return MarginReceipt(
            status="unavailable",
            formula_version=formula_ver,
            margin_type=margin_type,
            unavailable_reason=(
                f"Missing {reporting_scope} {num_metric} or revenue operand for {margin_type}."
            ),
        )

    latest_revs: dict[date, FinancialFact] = {}
    for rev in revs:
        latest_revs[rev.period_end] = rev
    latest_nums: dict[date, FinancialFact] = {}
    for num in nums:
        latest_nums[num.period_end] = num

    matched_pair: tuple[FinancialFact, FinancialFact] | None = None
    for period_end in sorted(latest_revs.keys(), reverse=True):
        rev = latest_revs[period_end]
        candidate_num = latest_nums.get(period_end)
        if (
            candidate_num is not None
            and candidate_num.currency == rev.currency
            and candidate_num.unit_scale == rev.unit_scale
            and (
                candidate_num.period_start is None
                or rev.period_start is None
                or candidate_num.period_start == rev.period_start
            )
        ):
            matched_pair = (candidate_num, rev)
            break

    if matched_pair is None:
        return MarginReceipt(
            status="unavailable",
            formula_version=formula_ver,
            margin_type=margin_type,
            unavailable_reason=(
                f"No aligned period, duration, and unit pair found between {num_metric} and revenue."
            ),
        )

    num_fact, rev_fact = matched_pair
    if rev_fact.value_decimal == Decimal("0"):
        return MarginReceipt(
            status="unavailable",
            formula_version=formula_ver,
            margin_type=margin_type,
            period_label=rev_fact.period_label,
            numerator_fact_id=num_fact.fact_id,
            denominator_fact_id=rev_fact.fact_id,
            numerator_value=num_fact.value_decimal,
            denominator_value=rev_fact.value_decimal,
            unavailable_reason="Revenue denominator is zero; margin percentage is undefined.",
        )

    margin_pct = ((num_fact.value_decimal / rev_fact.value_decimal) * Decimal("100")).quantize(_Q2)
    return MarginReceipt(
        status="computed",
        formula_version=formula_ver,
        margin_type=margin_type,
        period_label=rev_fact.period_label,
        numerator_fact_id=num_fact.fact_id,
        denominator_fact_id=rev_fact.fact_id,
        numerator_value=num_fact.value_decimal,
        denominator_value=rev_fact.value_decimal,
        margin_pct=margin_pct,
    )


def _validate_price_series(
    prices: list[PriceObservation],
    *,
    min_points: int,
    max_allowed_gap_days: int,
) -> tuple[list[PriceObservation], int, str | None]:
    if len(prices) < min_points:
        return [], 0, f"At least {min_points} price observations are required (got {len(prices)})."

    ordered = sorted(prices, key=lambda p: p.trade_date)
    if any(p.adjusted_close <= Decimal("0") for p in ordered):
        return [], 0, "Price series contains a zero or negative baseline price (undefined return)."

    gaps = 0
    for prev, curr in zip(ordered, ordered[1:], strict=False):
        delta = (curr.trade_date - prev.trade_date).days
        if delta <= 0:
            return [], 0, "Duplicate or non-increasing trade dates in price series."
        if delta > max_allowed_gap_days:
            gaps += 1

    if gaps > 0:
        return (
            ordered,
            gaps,
            f"Missing price observations: {gaps} gap(s) exceed {max_allowed_gap_days} calendar days.",
        )
    return ordered, 0, None


def compute_price_return(
    prices: list[PriceObservation],
    *,
    max_allowed_gap_days: int = 7,
) -> PriceReturnReceipt:
    """Compute cumulative simple percentage return over contiguous price observations."""
    ordered, gaps, err = _validate_price_series(
        prices,
        min_points=2,
        max_allowed_gap_days=max_allowed_gap_days,
    )
    if err is not None:
        return PriceReturnReceipt(
            status="unavailable",
            observations_count=len(prices),
            missing_day_gaps=gaps,
            unavailable_reason=err,
        )

    start, end = ordered[0], ordered[-1]
    pct = (
        ((end.adjusted_close - start.adjusted_close) / start.adjusted_close) * Decimal("100")
    ).quantize(_Q2)
    return PriceReturnReceipt(
        status="computed",
        start_date=start.trade_date,
        end_date=end.trade_date,
        start_price=start.adjusted_close,
        end_price=end.adjusted_close,
        total_return_pct=pct,
        observations_count=len(ordered),
        missing_day_gaps=0,
    )


def compute_volatility(
    prices: list[PriceObservation],
    *,
    max_allowed_gap_days: int = 7,
    annualization_factor: int = 252,
) -> VolatilityReceipt:
    """Compute sample daily and annualized return volatility (ddof=1) using NumPy."""
    ordered, _, err = _validate_price_series(
        prices,
        min_points=3,
        max_allowed_gap_days=max_allowed_gap_days,
    )
    if err is not None:
        return VolatilityReceipt(
            status="unavailable",
            observations_count=len(prices),
            annualization_factor=annualization_factor,
            unavailable_reason=err,
        )

    closes = np.array([float(p.adjusted_close) for p in ordered], dtype=np.float64)
    returns = np.diff(closes) / closes[:-1]
    daily_std = float(np.std(returns, ddof=1))
    ann_std = daily_std * math.sqrt(annualization_factor)

    return VolatilityReceipt(
        status="computed",
        observations_count=len(ordered),
        returns_count=int(returns.size),
        annualization_factor=annualization_factor,
        daily_volatility_pct=Decimal(str(round(daily_std * 100.0, 4))).quantize(_Q2),
        annualized_volatility_pct=Decimal(str(round(ann_std * 100.0, 4))).quantize(_Q2),
    )


def compute_max_drawdown(
    prices: list[PriceObservation],
    *,
    max_allowed_gap_days: int = 7,
) -> DrawdownReceipt:
    """Compute peak-to-trough maximum drawdown percentage in exact Decimal arithmetic."""
    ordered, _, err = _validate_price_series(
        prices,
        min_points=2,
        max_allowed_gap_days=max_allowed_gap_days,
    )
    if err is not None:
        return DrawdownReceipt(status="unavailable", unavailable_reason=err)

    running_peak = ordered[0]
    best_peak = ordered[0]
    best_trough = ordered[0]
    max_dd = Decimal("0")

    for obs in ordered[1:]:
        if obs.adjusted_close > running_peak.adjusted_close:
            running_peak = obs
        dd = (obs.adjusted_close - running_peak.adjusted_close) / running_peak.adjusted_close
        if dd < max_dd:
            max_dd = dd
            best_peak = running_peak
            best_trough = obs

    return DrawdownReceipt(
        status="computed",
        peak_date=best_peak.trade_date,
        peak_price=best_peak.adjusted_close,
        trough_date=best_trough.trade_date,
        trough_price=best_trough.adjusted_close,
        max_drawdown_pct=(max_dd * Decimal("100")).quantize(_Q2),
    )
