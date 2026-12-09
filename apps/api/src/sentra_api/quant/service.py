"""Deterministic financial growth calculation over eligible comparable facts."""

from decimal import Decimal

from sentra_api.contracts.atlas import FinancialFact, ReportingScope
from sentra_api.contracts.phase5 import GrowthCalculationResult


def compute_revenue_growth(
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

    # Group by (currency, unit_scale) and pick the latest compatible pair
    by_unit: dict[tuple[str, str], list[FinancialFact]] = {}
    for fact in matching:
        by_unit.setdefault((fact.currency, fact.unit_scale), []).append(fact)

    best_pair: tuple[FinancialFact, FinancialFact] | None = None
    for group in by_unit.values():
        ordered = sorted(group, key=lambda f: f.period_end)
        # Deduplicate distinct period_end dates, keeping latest fact per period_end
        distinct_by_end = {f.period_end: f for f in ordered}
        periods = [distinct_by_end[k] for k in sorted(distinct_by_end)]
        if len(periods) < 2:
            continue
        prev, curr = periods[-2], periods[-1]
        if prev.period_start and curr.period_start:
            prev_days = (prev.period_end - prev.period_start).days
            curr_days = (curr.period_end - curr.period_start).days
            if abs(prev_days - curr_days) > 10:
                continue
        if best_pair is None or curr.period_end > best_pair[1].period_end:
            best_pair = (prev, curr)

    if best_pair is None:
        return GrowthCalculationResult(
            status="unavailable",
            metric_key=metric_key,
            unavailable_reason=(
                "No comparable period pair found with matching units, scope, and period duration."
            ),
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
            unit=curr.display_unit,
            unavailable_reason="Previous period baseline is zero; percentage growth is undefined.",
        )

    pct = (
        ((curr.value_decimal - prev.value_decimal) / prev.value_decimal) * Decimal("100")
    ).quantize(Decimal("0.01"))
    return GrowthCalculationResult(
        status="computed",
        metric_key=metric_key,
        previous_fact_id=prev.fact_id,
        current_fact_id=curr.fact_id,
        previous_period=prev.period_label,
        current_period=curr.period_label,
        previous_value=prev.value_decimal,
        current_value=curr.value_decimal,
        unit=curr.display_unit,
        percentage_change=pct,
    )
