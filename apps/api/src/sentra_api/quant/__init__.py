"""Quant module: deterministic Decimal financial and time-series receipts."""

from sentra_api.quant.service import (
    compute_growth_receipt,
    compute_margin_receipt,
    compute_max_drawdown,
    compute_price_return,
    compute_revenue_growth,
    compute_volatility,
)

__all__ = [
    "compute_growth_receipt",
    "compute_margin_receipt",
    "compute_max_drawdown",
    "compute_price_return",
    "compute_revenue_growth",
    "compute_volatility",
]
