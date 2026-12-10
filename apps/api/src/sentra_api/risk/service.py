"""Paper portfolio constraint evaluation and deterministic stress scenario P&L."""

from decimal import Decimal

from sentra_api.contracts.phase6 import (
    ConstraintViolation,
    HoldingStressResult,
    PaperRiskRequest,
    PaperRiskResponse,
)
from sentra_api.contracts.temporal import parse_as_of_cutoff
from sentra_api.quant.service import compute_volatility
from sentra_api.storage.phase6_repo import Phase6Repository

_Q2 = Decimal("0.01")


class RiskService:
    """Evaluates paper portfolio exposures, limits, and deterministic stress losses."""

    def __init__(self, *, phase6_repo: Phase6Repository) -> None:
        self._p6 = phase6_repo

    def simulate_paper_portfolio(self, req: PaperRiskRequest) -> PaperRiskResponse:
        cutoff = parse_as_of_cutoff(req.as_of)

        if not req.total_capital_inr.is_finite() or req.total_capital_inr <= Decimal("0"):
            return PaperRiskResponse(
                status="unavailable",
                scenario_id=req.scenario.scenario_id,
                scenario_name=req.scenario.name,
                as_of=req.as_of,
                total_capital_inr=req.total_capital_inr if req.total_capital_inr.is_finite() else Decimal("0"),
                unavailable_reason="Total portfolio capital must be finite and strictly positive (zero denominator).",
            )

        if not req.holdings:
            return PaperRiskResponse(
                status="unavailable",
                scenario_id=req.scenario.scenario_id,
                scenario_name=req.scenario.name,
                as_of=req.as_of,
                total_capital_inr=req.total_capital_inr,
                unavailable_reason="Paper portfolio contains no holdings.",
            )

        if (
            not req.scenario.market_shock_pct.is_finite()
            or any(not h.notional_inr.is_finite() for h in req.holdings)
        ):
            return PaperRiskResponse(
                status="unavailable",
                scenario_id=req.scenario.scenario_id,
                scenario_name=req.scenario.name,
                as_of=req.as_of,
                total_capital_inr=req.total_capital_inr,
                unavailable_reason="Holdings and shock inputs must be finite numeric decimals.",
            )

        gross_exposure_inr = sum((abs(h.notional_inr) for h in req.holdings), Decimal("0"))
        net_invested_inr = sum((h.notional_inr for h in req.holdings), Decimal("0"))
        gross_exposure_pct = ((gross_exposure_inr / req.total_capital_inr) * Decimal("100")).quantize(_Q2)
        cash_buffer_pct = (
            ((req.total_capital_inr - net_invested_inr) / req.total_capital_inr) * Decimal("100")
        ).quantize(_Q2)

        violations: list[ConstraintViolation] = []
        sector_totals: dict[str, Decimal] = {}
        company_totals: dict[str, tuple[Decimal, str]] = {}
        holding_results: list[HoldingStressResult] = []
        total_pnl = Decimal("0")

        for h in req.holdings:
            weight_pct = ((h.notional_inr / req.total_capital_inr) * Decimal("100")).quantize(_Q2)
            abs_weight = abs(weight_pct)
            sector_totals[h.sector] = (
                sector_totals.get(h.sector, Decimal("0")) + abs_weight
            ).quantize(_Q2)
            prev_co_weight, prev_label = company_totals.get(h.company_id, (Decimal("0"), h.label))
            company_totals[h.company_id] = ((prev_co_weight + abs_weight).quantize(_Q2), prev_label)

            hist_vol: Decimal | None = None
            vol_status = "not_requested"
            if req.limits.max_holding_volatility_pct is not None:
                prices = self._p6.list_prices(
                    company_id=h.company_id,
                    cutoff=cutoff,
                    cutoff_mode=req.cutoff_mode,
                )
                vol_rcpt = compute_volatility(prices)
                if vol_rcpt.status == "computed" and vol_rcpt.annualized_volatility_pct is not None:
                    hist_vol = vol_rcpt.annualized_volatility_pct
                    vol_status = "computed"
                    if hist_vol > req.limits.max_holding_volatility_pct:
                        violations.append(
                            ConstraintViolation(
                                rule="max_holding_volatility_pct",
                                target=h.company_id,
                                actual_value=hist_vol,
                                limit_value=req.limits.max_holding_volatility_pct,
                                detail=(
                                    f"Holding {h.label} annualized volatility {hist_vol}% exceeds limit "
                                    f"{req.limits.max_holding_volatility_pct}%."
                                ),
                            )
                        )
                else:
                    vol_status = f"unavailable: {vol_rcpt.unavailable_reason}"

            shock_pct = req.scenario.company_shocks_pct.get(
                h.company_id,
                req.scenario.sector_shocks_pct.get(h.sector, req.scenario.market_shock_pct),
            )
            pnl = (h.notional_inr * (shock_pct / Decimal("100"))).quantize(_Q2)
            stressed_val = (h.notional_inr + pnl).quantize(_Q2)
            total_pnl += pnl

            holding_results.append(
                HoldingStressResult(
                    company_id=h.company_id,
                    label=h.label,
                    sector=h.sector,
                    notional_inr=h.notional_inr,
                    weight_pct=weight_pct,
                    applied_shock_pct=shock_pct,
                    stressed_pnl_inr=pnl,
                    stressed_value_inr=stressed_val,
                    historical_volatility_pct=hist_vol,
                    volatility_status=vol_status,
                )
            )

        for company_id, (co_pct, co_label) in company_totals.items():
            if co_pct > req.limits.max_single_position_pct:
                violations.append(
                    ConstraintViolation(
                        rule="max_single_position_pct",
                        target=company_id,
                        actual_value=co_pct,
                        limit_value=req.limits.max_single_position_pct,
                        detail=(
                            f"Issuer {co_label} ({company_id}) combined weight {co_pct}% exceeds limit "
                            f"{req.limits.max_single_position_pct}%."
                        ),
                    )
                )

        for sector, sec_pct in sector_totals.items():
            if sec_pct > req.limits.max_sector_exposure_pct:
                violations.append(
                    ConstraintViolation(
                        rule="max_sector_exposure_pct",
                        target=sector,
                        actual_value=sec_pct,
                        limit_value=req.limits.max_sector_exposure_pct,
                        detail=(
                            f"Sector {sector} exposure {sec_pct}% exceeds limit "
                            f"{req.limits.max_sector_exposure_pct}%."
                        ),
                    )
                )

        if gross_exposure_pct > req.limits.max_gross_exposure_pct:
            violations.append(
                ConstraintViolation(
                    rule="max_gross_exposure_pct",
                    target="portfolio",
                    actual_value=gross_exposure_pct,
                    limit_value=req.limits.max_gross_exposure_pct,
                    detail=(
                        f"Gross exposure {gross_exposure_pct}% exceeds limit "
                        f"{req.limits.max_gross_exposure_pct}%."
                    ),
                )
            )

        if cash_buffer_pct < req.limits.min_cash_buffer_pct:
            violations.append(
                ConstraintViolation(
                    rule="min_cash_buffer_pct",
                    target="portfolio",
                    actual_value=cash_buffer_pct,
                    limit_value=req.limits.min_cash_buffer_pct,
                    detail=(
                        f"Cash buffer {cash_buffer_pct}% is below minimum "
                        f"{req.limits.min_cash_buffer_pct}%."
                    ),
                )
            )

        portfolio_ret_pct = ((total_pnl / req.total_capital_inr) * Decimal("100")).quantize(_Q2)
        return PaperRiskResponse(
            status="computed",
            scenario_id=req.scenario.scenario_id,
            scenario_name=req.scenario.name,
            as_of=req.as_of,
            total_capital_inr=req.total_capital_inr,
            gross_exposure_inr=gross_exposure_inr.quantize(_Q2),
            gross_exposure_pct=gross_exposure_pct,
            cash_buffer_pct=cash_buffer_pct,
            sector_exposures_pct=sector_totals,
            violations=violations,
            holding_results=holding_results,
            total_stressed_pnl_inr=total_pnl.quantize(_Q2),
            portfolio_stressed_return_pct=portfolio_ret_pct,
        )
