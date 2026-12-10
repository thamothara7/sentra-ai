"use client";

import { useState } from "react";
import { Play, Sparkles } from "lucide-react";
import { WorkspaceShell } from "@/components/workspace-shell";
import {
  clientApiFetch,
  type CompanySummary,
  type ForecastEvaluateResponse,
  type PriceObservationRecord,
  type QuantReceiptSuiteResponse,
} from "@/lib/sentra-api";

interface ForecastClientProps {
  backendConnected: boolean;
  backendError: string | null;
  companies: CompanySummary[];
  initialCompany: string;
  initialAsOf: string;
  initialPrices: PriceObservationRecord[];
  initialQuant: QuantReceiptSuiteResponse | null;
  initialForecast: ForecastEvaluateResponse | null;
}

function buildSyntheticPrices(companyId: string) {
  // 68 sequential weekdays up to 2026-05-21 (satisfies default 37 labeled samples + 2*5 purge gaps)
  const observations: {
    trade_date: string;
    close_price: string;
    adjusted_close: string;
  }[] = [];
  const end = new Date("2026-05-21T00:00:00Z");
  const dates: Date[] = [];
  const cursor = new Date(end);
  while (dates.length < 68) {
    const day = cursor.getUTCDay();
    if (day !== 0 && day !== 6) {
      dates.push(new Date(cursor));
    }
    cursor.setUTCDate(cursor.getUTCDate() - 1);
  }
  dates.reverse();

  let price = 940.0;
  for (let i = 0; i < dates.length; i++) {
    const wave = Math.sin(i * 0.45) * 8.5 + (i % 5 === 0 ? -6.0 : 2.8);
    price = Math.max(700, Math.round((price + wave) * 100) / 100);
    const iso = dates[i].toISOString().slice(0, 10);
    observations.push({
      trade_date: iso,
      close_price: price.toFixed(2),
      adjusted_close: price.toFixed(2),
    });
  }
  return {
    company_id: companyId,
    currency: "INR",
    provider: "Project-authored synthetic fixture",
    usage_basis: "DEMO DATA offline forecast and risk verification",
    attribution: "Sentra synthetic price fixture",
    is_synthetic: true,
    published_at: "2026-05-21T16:00:00+05:30",
    observed_at: "2026-05-21T16:05:00+05:30",
    permissions: {
      retrieval: "allowed",
      retention: "allowed",
      excerpt_display: "allowed",
      model_processing: "allowed",
      public_export: "allowed",
    },
    observations,
  };
}

export function ForecastClient({
  backendConnected,
  backendError,
  companies,
  initialCompany,
  initialAsOf,
  initialPrices,
  initialQuant,
  initialForecast,
}: ForecastClientProps) {
  const [companyId, setCompanyId] = useState(
    initialCompany || companies[0]?.company_id || "company-a-synthetic",
  );
  const [asOf, setAsOf] = useState(initialAsOf || "2026-05-21");
  const [cutoffMode, setCutoffMode] = useState<"replay" | "public">("replay");
  const [horizon, setHorizon] = useState("5");
  const [lookback, setLookback] = useState("5");
  const [thresholdReturn, setThresholdReturn] = useState("0");
  const [abstentionMargin, setAbstentionMargin] = useState("0.05");
  const [nFolds, setNFolds] = useState("3");

  const [pricesCount, setPricesCount] = useState(initialPrices.length);
  const [quant, setQuant] = useState<QuantReceiptSuiteResponse | null>(
    initialQuant,
  );
  const [forecast, setForecast] = useState<ForecastEvaluateResponse | null>(
    initialForecast,
  );
  const [busy, setBusy] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  async function runEvaluation(targetCompany = companyId) {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg("Running Quant receipt suite and walk-forward forecast…");
    try {
      const priceQuery = new URLSearchParams({
        company_id: targetCompany,
        cutoff_mode: cutoffMode,
      });
      if (asOf) priceQuery.set("as_of", asOf);

      const [pricesRes, quantRes, forecastRes] = await Promise.all([
        clientApiFetch<PriceObservationRecord[]>(
          `/api/prices?${priceQuery.toString()}`,
        ),
        clientApiFetch<QuantReceiptSuiteResponse>("/api/quant/receipts", {
          company_id: targetCompany,
          as_of: asOf || null,
          cutoff_mode: cutoffMode,
          reporting_scope: "Consolidated",
        }),
        clientApiFetch<ForecastEvaluateResponse>("/api/forecast/evaluate", {
          company_id: targetCompany,
          as_of: asOf || null,
          cutoff_mode: cutoffMode,
          n_folds: Number(nFolds),
          spec: {
            event_id: "positive_forward_return",
            horizon_steps: Number(horizon),
            lookback_steps: Number(lookback),
            threshold_return: thresholdReturn,
            abstention_margin: Number(abstentionMargin),
          },
        }),
      ]);
      setPricesCount(pricesRes.length);
      setQuant(quantRes);
      setForecast(forecastRes);
      setStatusMsg(
        `Evaluated ${forecastRes.total_eligible_observations} price observations (${forecastRes.status}).`,
      );
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Forecast evaluation failed.",
      );
      setStatusMsg(null);
    } finally {
      setBusy(false);
    }
  }

  async function seedDemoPrices() {
    setBusy(true);
    setErrorMsg(null);
    setStatusMsg("Importing synthetic DEMO DATA price series…");
    try {
      await clientApiFetch("/api/prices/import", buildSyntheticPrices(companyId));
      await runEvaluation(companyId);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Failed to import synthetic prices.",
      );
      setBusy(false);
    }
  }

  return (
    <WorkspaceShell
      currentRoute="/forecast"
      routeLabel="Forecast"
      modeLabel={forecast?.is_synthetic_data !== false ? "DEMO DATA" : "GENUINE FILING"}
      backendLabel={backendConnected ? "Live API connected" : "Backend offline"}
      skipLabel="Skip to Forecast Research"
    >
      <div id="main-content" tabIndex={-1} className="page-body">
        <header className="page-header">
          <div>
            <p className="kicker">Quant receipts & walk-forward calibration</p>
            <h1>Forecast Research</h1>
            <p className="muted">
              Evaluate pre-defined forward-return events with expanding chronological folds, horizon-aware purge gaps, disjoint Platt calibration, and baseline Brier comparison.
            </p>
          </div>
          {backendConnected && (
            <button
              type="button"
              className="secondary-btn"
              onClick={seedDemoPrices}
              disabled={busy}
            >
              <Sparkles size={14} /> Load synthetic prices (DEMO DATA)
            </button>
          )}
        </header>

        {!backendConnected ? (
          <div className="alert-box error" role="alert">
            <strong className="rejected">Research API unavailable: </strong>
            {backendError || "Start the FastAPI backend to evaluate Quant receipts and Forecast calibration."}
          </div>
        ) : (
          <>
            {backendError && (
              <div className="alert-box error" role="alert">
                <strong className="rejected">Initial data warning: </strong>
                {backendError}
              </div>
            )}
            <form
              className="control-bar"
              onSubmit={(e) => {
                e.preventDefault();
                runEvaluation();
              }}
            >
              <div className="field">
                <label htmlFor="f-company">Company</label>
                <select
                  id="f-company"
                  value={companyId}
                  onChange={(e) => setCompanyId(e.target.value)}
                >
                  {companies.length ? (
                    companies.map((c) => (
                      <option key={c.company_id} value={c.company_id}>
                        {c.display_name} ({c.company_id})
                      </option>
                    ))
                  ) : (
                    <option value="company-a-synthetic">
                      company-a-synthetic
                    </option>
                  )}
                </select>
              </div>
              <div className="field">
                <label htmlFor="f-date">As-of date</label>
                <input
                  id="f-date"
                  type="date"
                  value={asOf}
                  onChange={(e) => setAsOf(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="f-mode">Cutoff mode</label>
                <select
                  id="f-mode"
                  value={cutoffMode}
                  onChange={(e) =>
                    setCutoffMode(e.target.value as "replay" | "public")
                  }
                >
                  <option value="replay">replay</option>
                  <option value="public">public</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="f-horizon">Horizon (steps)</label>
                <input
                  id="f-horizon"
                  type="number"
                  min={1}
                  max={60}
                  value={horizon}
                  onChange={(e) => setHorizon(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="f-lookback">Lookback</label>
                <input
                  id="f-lookback"
                  type="number"
                  min={2}
                  max={30}
                  value={lookback}
                  onChange={(e) => setLookback(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="f-thresh">Threshold return</label>
                <input
                  id="f-thresh"
                  type="number"
                  step="0.01"
                  value={thresholdReturn}
                  onChange={(e) => setThresholdReturn(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="f-margin">Abstention margin</label>
                <input
                  id="f-margin"
                  type="number"
                  min={0}
                  max={0.45}
                  step="0.01"
                  value={abstentionMargin}
                  onChange={(e) => setAbstentionMargin(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="f-folds">Folds</label>
                <input
                  id="f-folds"
                  type="number"
                  min={1}
                  max={10}
                  value={nFolds}
                  onChange={(e) => setNFolds(e.target.value)}
                />
              </div>
              <button type="submit" className="apply" disabled={busy}>
                <Play size={14} /> {busy ? "Evaluating…" : "Evaluate"}
              </button>
            </form>

            {statusMsg && (
              <p className="muted" role="status" style={{ marginTop: 10 }}>
                {statusMsg}
              </p>
            )}
            {errorMsg && (
              <div className="alert-box error" role="alert">
                {errorMsg}
              </div>
            )}

            <div className="panel-grid">
              <section className="card" aria-label="Forecast outcome">
                <p className="kicker">
                  Eligible prices: {pricesCount} ·{" "}
                  {forecast?.is_synthetic_data !== false ? "DEMO DATA" : "GENUINE FILING"}
                </p>
                <h2>
                  Forecast status:{" "}
                  <span
                    className={
                      forecast?.status === "completed" ? "supported" : "review"
                    }
                  >
                    {forecast?.status ?? "not run"}
                  </span>
                </h2>
                {forecast && (
                  <dl className="meta">
                    <div>
                      <dt>Event definition</dt>
                      <dd>{forecast.event_definition}</dd>
                    </div>
                    <div>
                      <dt>Observations / labels</dt>
                      <dd>
                        {forecast.total_eligible_observations} /{" "}
                        {forecast.total_eligible_labels}
                      </dd>
                    </div>
                    <div>
                      <dt>Latest feature date</dt>
                      <dd>{forecast.latest_feature_date ?? "Unavailable"}</dd>
                    </div>
                    <div>
                      <dt>Predicted probability</dt>
                      <dd>
                        {forecast.prediction_abstained
                          ? `Abstained (${forecast.abstention_reason ?? "below margin"})`
                          : `${((forecast.predicted_probability ?? 0) * 100).toFixed(2)}%`}
                      </dd>
                    </div>
                    <div>
                      <dt>Historical baseline</dt>
                      <dd>
                        {forecast.baseline_probability !== null
                          ? `${(forecast.baseline_probability * 100).toFixed(2)}%`
                          : "Unavailable"}
                      </dd>
                    </div>
                  </dl>
                )}
              </section>

              <section className="card" aria-label="Quant receipt suite">
                <p className="kicker">Deterministic receipts</p>
                <h2>Accounting & price metrics</h2>
                {quant ? (
                  <dl className="meta">
                    <div>
                      <dt>Revenue growth</dt>
                      <dd>
                        {quant.revenue_growth.status === "computed"
                          ? `${quant.revenue_growth.percentage_change}%`
                          : quant.revenue_growth.unavailable_reason}
                      </dd>
                    </div>
                    <div>
                      <dt>Net profit growth</dt>
                      <dd>
                        {quant.net_profit_growth.status === "computed"
                          ? `${quant.net_profit_growth.percentage_change}%`
                          : quant.net_profit_growth.unavailable_reason}
                      </dd>
                    </div>
                    <div>
                      <dt>Simple price return</dt>
                      <dd>
                        {quant.price_return.status === "computed"
                          ? `${quant.price_return.total_return_pct}% (${quant.price_return.start_date} → ${quant.price_return.end_date})`
                          : quant.price_return.unavailable_reason}
                      </dd>
                    </div>
                    <div>
                      <dt>Annualized volatility</dt>
                      <dd>
                        {quant.volatility.status === "computed"
                          ? `${quant.volatility.annualized_volatility_pct}%`
                          : quant.volatility.unavailable_reason}
                      </dd>
                    </div>
                    <div>
                      <dt>Max drawdown</dt>
                      <dd>
                        {quant.max_drawdown.status === "computed"
                          ? `${quant.max_drawdown.max_drawdown_pct}%`
                          : quant.max_drawdown.unavailable_reason}
                      </dd>
                    </div>
                    {quant.margins.map((m) => (
                      <div key={m.margin_type}>
                        <dt>
                          {m.margin_type.replaceAll("_", " ")}
                          {m.period_label ? ` (${m.period_label})` : ""}
                        </dt>
                        <dd>
                          {m.status === "computed"
                            ? `${m.margin_pct}% (${m.numerator_value} / ${m.denominator_value})`
                            : m.unavailable_reason}
                        </dd>
                      </div>
                    ))}
                  </dl>
                ) : (
                  <p className="muted">Quant receipts unavailable.</p>
                )}
              </section>
            </div>

            {forecast?.baseline_model && forecast?.logistic_model && (
              <section className="card" style={{ marginTop: 22 }} aria-label="Model comparison and calibration">
                <h2>Held-out walk-forward comparison</h2>
                <div
                  className="data-table-wrap"
                  tabIndex={0}
                  role="region"
                  aria-label="Model Brier comparison table"
                >
                  <table className="data-table">
                    <caption>Baseline vs Platt-calibrated logistic model comparison</caption>
                    <thead>
                      <tr>
                        <th scope="col">Model</th>
                        <th scope="col" className="num">Eval samples</th>
                        <th scope="col" className="num">Covered</th>
                        <th scope="col" className="num">Abstentions</th>
                        <th scope="col" className="num">Coverage</th>
                        <th scope="col" className="num">Brier score</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[forecast.baseline_model, forecast.logistic_model].map((m) => (
                        <tr key={m.model_name}>
                          <td>
                            <strong>{m.model_name}</strong>
                          </td>
                          <td className="num">{m.total_eval_samples}</td>
                          <td className="num">{m.covered_samples}</td>
                          <td className="num">{m.abstentions_count}</td>
                          <td className="num">{(m.coverage * 100).toFixed(1)}%</td>
                          <td className="num">
                            {m.brier_score !== null ? m.brier_score.toFixed(6) : "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {forecast.logistic_model.calibration_bins.length > 0 && (() => {
                  const sortedBins = [...forecast.logistic_model.calibration_bins].sort(
                    (a, b) => a.avg_predicted_prob - b.avg_predicted_prob,
                  );
                  const points = sortedBins
                    .map((b) => {
                      const x = 34 + Math.max(0, Math.min(1, b.avg_predicted_prob)) * 266;
                      const y = 122 - Math.max(0, Math.min(1, b.empirical_frequency)) * 108;
                      return `${x.toFixed(1)},${y.toFixed(1)}`;
                    })
                    .join(" ");
                  return (
                    <>
                      <div style={{ marginTop: 18 }}>
                        <svg
                          viewBox="0 0 320 150"
                          width="100%"
                          height="150"
                          role="img"
                          aria-label="Calibration reliability curve comparing predicted probabilities with empirical frequencies"
                          style={{ maxWidth: 440, display: "block", overflow: "visible" }}
                        >
                          <title>Calibration reliability curve vs ideal y = x diagonal</title>
                          <line x1="34" y1="14" x2="34" y2="122" stroke="var(--border)" strokeWidth="1" />
                          <line x1="34" y1="122" x2="300" y2="122" stroke="var(--border)" strokeWidth="1" />
                          <line
                            x1="34"
                            y1="122"
                            x2="300"
                            y2="14"
                            stroke="var(--muted)"
                            strokeWidth="1"
                            strokeDasharray="4 4"
                          />
                          <text x="12" y="18" fill="var(--muted)" fontSize="10">1.0</text>
                          <text x="12" y="124" fill="var(--muted)" fontSize="10">0.0</text>
                          <text x="34" y="140" fill="var(--muted)" fontSize="10">0.0 predicted</text>
                          <text x="272" y="140" fill="var(--muted)" fontSize="10">1.0</text>
                          {sortedBins.length >= 2 && (
                            <polyline
                              fill="none"
                              stroke="var(--accent)"
                              strokeWidth="2"
                              points={points}
                            />
                          )}
                          {sortedBins.map((b) => {
                            const cx = 34 + Math.max(0, Math.min(1, b.avg_predicted_prob)) * 266;
                            const cy = 122 - Math.max(0, Math.min(1, b.empirical_frequency)) * 108;
                            return (
                              <circle
                                key={b.bin_label}
                                cx={cx}
                                cy={cy}
                                r="4"
                                fill="var(--accent)"
                                stroke="var(--bg)"
                                strokeWidth="1.5"
                              >
                                <title>
                                  {b.bin_label}: pred {b.avg_predicted_prob.toFixed(3)}, emp {b.empirical_frequency.toFixed(3)} ({b.count})
                                </title>
                              </circle>
                            );
                          })}
                        </svg>
                      </div>
                      <div
                        className="data-table-wrap"
                        style={{ marginTop: 18 }}
                        tabIndex={0}
                        role="region"
                        aria-label="Calibration bins table"
                      >
                        <table className="data-table">
                          <caption>Platt-calibrated logistic reliability bins</caption>
                          <thead>
                            <tr>
                              <th scope="col">Predicted bin</th>
                              <th scope="col" className="num">Count</th>
                              <th scope="col" className="num">Avg predicted prob</th>
                              <th scope="col" className="num">Empirical frequency</th>
                            </tr>
                          </thead>
                          <tbody>
                            {forecast.logistic_model.calibration_bins.map((b) => (
                              <tr key={b.bin_label}>
                                <td className="mono">{b.bin_label}</td>
                                <td className="num">{b.count}</td>
                                <td className="num">{b.avg_predicted_prob.toFixed(4)}</td>
                                <td className="num">{b.empirical_frequency.toFixed(4)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  );
                })()}

                {forecast.folds.length > 0 && (
                  <div
                    className="data-table-wrap"
                    style={{ marginTop: 18 }}
                    tabIndex={0}
                    role="region"
                    aria-label="Chronological folds table"
                  >
                    <table className="data-table">
                      <caption>Expanding chronological folds with horizon purge gaps</caption>
                      <thead>
                        <tr>
                          <th scope="col">Fold</th>
                          <th scope="col" className="num">Train</th>
                          <th scope="col" className="num">Purge gap</th>
                          <th scope="col" className="num">Calibration</th>
                          <th scope="col" className="num">Eval</th>
                          <th scope="col">Eval window</th>
                        </tr>
                      </thead>
                      <tbody>
                        {forecast.folds.map((f) => (
                          <tr key={f.fold_index}>
                            <td className="mono">Fold {f.fold_index + 1}</td>
                            <td className="num">{f.train_count}</td>
                            <td className="num">{f.purge_gap_steps}</td>
                            <td className="num">{f.calibration_count}</td>
                            <td className="num">{f.eval_count}</td>
                            <td className="mono">
                              {f.eval_start_date} → {f.eval_end_date}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            )}
          </>
        )}
      </div>
    </WorkspaceShell>
  );
}
