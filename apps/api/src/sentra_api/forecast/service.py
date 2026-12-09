"""Walk-forward chronological forecasting with horizon-aware purge gaps and disjoint calibration."""

import math
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import numpy as np
from numpy.typing import NDArray

from sentra_api.contracts.phase6 import (
    CalibrationBin,
    FoldSummary,
    ForecastEvaluateRequest,
    ForecastEvaluateResponse,
    ForecastEventSpec,
    ModelEvaluationSummary,
    PriceObservation,
)
from sentra_api.contracts.temporal import parse_as_of_cutoff
from sentra_api.storage.phase6_repo import Phase6Repository


@dataclass(slots=True)
class _Sample:
    feature_date: date
    outcome_date: date | None
    features: tuple[float, float, float]
    label: int | None


def _sigmoid(z: NDArray[np.float64]) -> NDArray[np.float64]:
    clipped = np.clip(z, -35.0, 35.0)
    return 1.0 / (1.0 + np.exp(-clipped))


def _fit_logistic_irls(
    x_std: NDArray[np.float64],
    y: NDArray[np.float64],
    *,
    l2_reg: float = 1.0,
) -> tuple[NDArray[np.float64], float]:
    """Fit L2-regularized logistic regression via damped Newton-Raphson (IRLS)."""
    n_samples, n_features = x_std.shape
    design = np.column_stack([np.ones(n_samples, dtype=np.float64), x_std])
    weights = np.zeros(n_features + 1, dtype=np.float64)
    reg_diag = np.eye(n_features + 1, dtype=np.float64) * l2_reg
    reg_diag[0, 0] = 1e-6

    for _ in range(30):
        logits = design @ weights
        probs = _sigmoid(logits)
        w_diag = np.maximum(probs * (1.0 - probs), 1e-8)
        grad = design.T @ (probs - y) + reg_diag @ weights
        hess = (design * w_diag[:, None]).T @ design + reg_diag
        step = np.linalg.solve(hess, grad)
        weights -= step
        if float(np.max(np.abs(step))) < 1e-8:
            break

    return weights[1:], float(weights[0])


def _fit_platt_calibrator(
    logits_cal: NDArray[np.float64],
    y_cal: NDArray[np.float64],
) -> tuple[float, float]:
    """Fit 1D Platt scaling p = sigmoid(a * z + c) on the disjoint calibration slice."""
    if np.unique(y_cal).size < 2:
        return 1.0, 0.0
    w, c = _fit_logistic_irls(logits_cal.reshape(-1, 1), y_cal, l2_reg=0.5)
    return float(w[0]), c


def _build_samples(
    prices: list[PriceObservation],
    spec: ForecastEventSpec,
) -> list[_Sample]:
    ordered = sorted(prices, key=lambda p: p.trade_date)
    n = len(ordered)
    k = spec.lookback_steps
    h = spec.horizon_steps
    if n <= k:
        return []

    closes = [float(p.adjusted_close) for p in ordered]
    samples: list[_Sample] = []
    for t in range(k, n):
        if closes[t] <= 0 or closes[t - 1] <= 0 or closes[t - k] <= 0:
            continue
        trailing_returns = [
            (closes[i] - closes[i - 1]) / closes[i - 1]
            for i in range(t - k + 1, t + 1)
        ]
        r1 = trailing_returns[-1]
        mom = (closes[t] - closes[t - k]) / closes[t - k]
        vol = float(np.std(np.array(trailing_returns, dtype=np.float64), ddof=1))

        outcome_date: date | None = None
        label: int | None = None
        if t + h < n and ordered[t].adjusted_close > Decimal("0"):
            outcome_date = ordered[t + h].trade_date
            fwd_ret = (ordered[t + h].adjusted_close - ordered[t].adjusted_close) / ordered[t].adjusted_close
            label = 1 if fwd_ret > spec.threshold_return else 0

        samples.append(
            _Sample(
                feature_date=ordered[t].trade_date,
                outcome_date=outcome_date,
                features=(r1, mom, vol),
                label=label,
            )
        )
    return samples


def _build_eval_summary(
    *,
    model_name: str,
    predictions: list[float],
    labels: list[int],
    abstention_margin: float,
) -> ModelEvaluationSummary:
    total = len(labels)
    covered_preds: list[float] = []
    covered_labels: list[int] = []
    abstentions = 0

    for pred, lbl in zip(predictions, labels, strict=True):
        if not math.isfinite(pred) or abs(pred - 0.5) < abstention_margin:
            abstentions += 1
        else:
            covered_preds.append(pred)
            covered_labels.append(lbl)

    covered = len(covered_labels)
    coverage = round(covered / total, 4) if total > 0 else 0.0
    brier: float | None = None
    bins: list[CalibrationBin] = []
    if covered > 0:
        brier = round(
            sum((p - y) ** 2 for p, y in zip(covered_preds, covered_labels, strict=True)) / covered,
            6,
        )
        edges = [(0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.01)]
        for lo, hi in edges:
            in_bin = [
                (p, y)
                for p, y in zip(covered_preds, covered_labels, strict=True)
                if lo <= p < hi
            ]
            if in_bin:
                bins.append(
                    CalibrationBin(
                        bin_label=f"[{lo:.1f}, {min(hi, 1.0):.1f}{']' if hi > 1.0 else ')'}",
                        count=len(in_bin),
                        avg_predicted_prob=round(sum(p for p, _ in in_bin) / len(in_bin), 4),
                        empirical_frequency=round(sum(y for _, y in in_bin) / len(in_bin), 4),
                    )
                )

    return ModelEvaluationSummary(
        model_name=model_name,
        total_eval_samples=total,
        covered_samples=covered,
        abstentions_count=abstentions,
        coverage=coverage,
        brier_score=brier,
        calibration_bins=bins,
    )


class ForecastService:
    """Runs chronological, purge-gapped, calibrated forecast evaluations."""

    def __init__(self, *, phase6_repo: Phase6Repository) -> None:
        self._p6 = phase6_repo

    def evaluate(self, req: ForecastEvaluateRequest) -> ForecastEvaluateResponse:
        cutoff = parse_as_of_cutoff(req.as_of)
        prices = self._p6.list_prices(
            company_id=req.company_id,
            cutoff=cutoff,
            cutoff_mode=req.cutoff_mode,
        )
        spec = req.spec
        event_def = (
            f"Forward {spec.horizon_steps}-step return > {spec.threshold_return} "
            f"({spec.event_id})"
        )
        all_samples = _build_samples(prices, spec)
        labeled = [s for s in all_samples if s.label is not None and s.outcome_date is not None]
        is_synth = all(p.is_synthetic for p in prices) if prices else True

        gap = spec.horizon_steps
        min_needed = (
            spec.min_train_samples
            + gap
            + spec.min_calibration_samples
            + gap
            + spec.min_eval_samples
        )
        if len(labeled) < min_needed:
            return ForecastEvaluateResponse(
                status="abstained",
                company_id=req.company_id,
                as_of=req.as_of,
                event_definition=event_def,
                spec=spec,
                total_eligible_observations=len(prices),
                total_eligible_labels=len(labeled),
                latest_feature_date=all_samples[-1].feature_date if all_samples else None,
                prediction_abstained=True,
                abstention_reason=(
                    f"Insufficient eligible labeled observations ({len(labeled)} < {min_needed} "
                    f"required for train={spec.min_train_samples}, cal={spec.min_calibration_samples}, "
                    f"eval={spec.min_eval_samples}, and 2x horizon purge gap={gap})."
                ),
                is_synthetic_data=is_synth,
            )

        # Build expanding chronological folds with horizon-aware purge gaps
        eval_anchor_start = spec.min_train_samples + gap + spec.min_calibration_samples + gap
        available_eval = len(labeled) - eval_anchor_start
        max_possible_folds = max(1, available_eval // spec.min_eval_samples)
        actual_folds = min(req.n_folds, max_possible_folds)
        eval_block = available_eval // actual_folds

        fold_summaries: list[FoldSummary] = []
        base_preds: list[float] = []
        logit_preds: list[float] = []
        eval_labels: list[int] = []

        x_all = np.array([s.features for s in labeled], dtype=np.float64)
        y_all = np.array([int(s.label or 0) for s in labeled], dtype=np.float64)

        for f_idx in range(actual_folds):
            ev_start = eval_anchor_start + f_idx * eval_block
            ev_end = len(labeled) if f_idx == actual_folds - 1 else ev_start + eval_block
            cal_end = ev_start - gap
            cal_start = max(
                spec.min_train_samples + gap,
                cal_end - max(spec.min_calibration_samples, (cal_end - gap) // 4),
            )
            train_end = cal_start - gap
            assert train_end >= spec.min_train_samples
            assert cal_end - cal_start >= spec.min_calibration_samples
            assert ev_end - ev_start >= spec.min_eval_samples

            x_tr, y_tr = x_all[:train_end], y_all[:train_end]
            x_cal, y_cal = x_all[cal_start:cal_end], y_all[cal_start:cal_end]
            x_ev, y_ev = x_all[ev_start:ev_end], y_all[ev_start:ev_end]

            # Baseline: empirical training frequency (clipped away from exact 0/1)
            p_freq = float(np.clip(np.mean(y_tr), 1e-4, 1.0 - 1e-4))
            base_preds.extend([p_freq] * len(y_ev))

            # Standardized Logistic Regression + Disjoint Platt Calibration
            mean_tr = np.mean(x_tr, axis=0)
            std_tr = np.std(x_tr, axis=0)
            std_tr = np.where(std_tr < 1e-9, 1.0, std_tr)
            w, b = _fit_logistic_irls((x_tr - mean_tr) / std_tr, y_tr)
            z_cal = ((x_cal - mean_tr) / std_tr) @ w + b
            a_platt, c_platt = _fit_platt_calibrator(z_cal, y_cal)

            z_ev = ((x_ev - mean_tr) / std_tr) @ w + b
            p_ev = _sigmoid(a_platt * z_ev + c_platt)
            logit_preds.extend([float(v) for v in p_ev])
            eval_labels.extend([int(v) for v in y_ev])

            fold_summaries.append(
                FoldSummary(
                    fold_index=f_idx + 1,
                    train_count=train_end,
                    purge_gap_steps=gap,
                    calibration_count=cal_end - cal_start,
                    eval_count=ev_end - ev_start,
                    train_start_date=labeled[0].feature_date,
                    train_end_date=labeled[train_end - 1].feature_date,
                    cal_start_date=labeled[cal_start].feature_date,
                    cal_end_date=labeled[cal_end - 1].feature_date,
                    eval_start_date=labeled[ev_start].feature_date,
                    eval_end_date=labeled[ev_end - 1].feature_date,
                )
            )

        baseline_summary = _build_eval_summary(
            model_name="historical_frequency_baseline",
            predictions=base_preds,
            labels=eval_labels,
            abstention_margin=spec.abstention_margin,
        )
        logistic_summary = _build_eval_summary(
            model_name="logistic_regression_calibrated",
            predictions=logit_preds,
            labels=eval_labels,
            abstention_margin=spec.abstention_margin,
        )

        # Fit final model on all resolved labels (split into train + gap + disjoint calibration)
        cal_end_final = len(labeled)
        cal_start_final = max(
            spec.min_train_samples + gap,
            cal_end_final - max(spec.min_calibration_samples, cal_end_final // 4),
        )
        train_end_final = cal_start_final - gap
        x_tr_f, y_tr_f = x_all[:train_end_final], y_all[:train_end_final]
        x_cal_f, y_cal_f = x_all[cal_start_final:cal_end_final], y_all[cal_start_final:cal_end_final]

        mean_f = np.mean(x_tr_f, axis=0)
        std_f = np.std(x_tr_f, axis=0)
        std_f = np.where(std_f < 1e-9, 1.0, std_f)
        w_f, b_f = _fit_logistic_irls((x_tr_f - mean_f) / std_f, y_tr_f)
        z_cal_f = ((x_cal_f - mean_f) / std_f) @ w_f + b_f
        a_f, c_f = _fit_platt_calibrator(z_cal_f, y_cal_f)

        latest_sample = all_samples[-1]
        x_latest = np.array([latest_sample.features], dtype=np.float64)
        z_latest = ((x_latest - mean_f) / std_f) @ w_f + b_f
        latest_prob = float(_sigmoid(a_f * z_latest + c_f)[0])
        latest_base = float(np.clip(np.mean(y_tr_f), 1e-4, 1.0 - 1e-4))

        abstained = (not math.isfinite(latest_prob)) or abs(latest_prob - 0.5) < spec.abstention_margin
        abstention_reason = (
            f"Calibrated probability {latest_prob:.4f} falls within abstention margin ±{spec.abstention_margin} of 0.50."
            if abstained
            else None
        )

        return ForecastEvaluateResponse(
            status="completed",
            company_id=req.company_id,
            as_of=req.as_of,
            event_definition=event_def,
            spec=spec,
            total_eligible_observations=len(prices),
            total_eligible_labels=len(labeled),
            folds=fold_summaries,
            baseline_model=baseline_summary,
            logistic_model=logistic_summary,
            latest_feature_date=latest_sample.feature_date,
            predicted_probability=None if abstained else round(latest_prob, 4),
            baseline_probability=round(latest_base, 4),
            prediction_abstained=abstained,
            abstention_reason=abstention_reason,
            is_synthetic_data=is_synth,
        )
