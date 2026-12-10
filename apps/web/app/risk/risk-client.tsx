"use client";

import { useState } from "react";
import { Play, Plus, Sparkles, Trash2 } from "lucide-react";
import { WorkspaceShell } from "@/components/workspace-shell";
import {
  clientApiFetch,
  type CompanySummary,
  type PaperRiskResponse,
} from "@/lib/sentra-api";

interface DraftHolding {
  id: number;
  company_id: string;
  sector: string;
  notional_inr: string;
}

interface RiskClientProps {
  backendConnected: boolean;
  backendError: string | null;
  companies: CompanySummary[];
  initialCompany: string;
  initialAsOf: string;
  initialResult: PaperRiskResponse | null;
}

export function RiskClient({
  backendConnected,
  backendError,
  companies,
  initialCompany,
  initialAsOf,
  initialResult,
}: RiskClientProps) {
  const defaultCompany =
    initialCompany || companies[0]?.company_id || "company-a-synthetic";
  const [holdings, setHoldings] = useState<DraftHolding[]>([
    {
      id: 1,
      company_id: defaultCompany,
      sector: "IT",
      notional_inr: "350",
    },
  ]);
  const [nextHoldingId, setNextHoldingId] = useState(2);
  const [asOf, setAsOf] = useState(initialAsOf || "2026-05-21");
  const [totalCapital, setTotalCapital] = useState("1000");
  const [maxSinglePct, setMaxSinglePct] = useState("25");
  const [maxSectorPct, setMaxSectorPct] = useState("40");
  const [minCashPct, setMinCashPct] = useState("10");
  const [maxVolPct, setMaxVolPct] = useState("40");
  const [scenarioName, setScenarioName] = useState("Hypothetical rate and margin shock");
  const [definitionNote, setDefinitionNote] = useState(
    "Paper simulation only: assume -10% valuation stress.",
  );
  const [marketShockPct, setMarketShockPct] = useState("-10");

  const [result, setResult] = useState<PaperRiskResponse | null>(initialResult);
  const [busy, setBusy] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  function updateHolding(
    id: number,
    patch: Partial<Omit<DraftHolding, "id">>,
  ) {
    setHoldings((prev) =>
      prev.map((h) => (h.id === id ? { ...h, ...patch } : h)),
    );
  }

  function addHolding() {
    const used = new Set(holdings.map((h) => h.company_id));
    const fallbackCompany =
      companies.find((c) => !used.has(c.company_id))?.company_id ||
      companies[0]?.company_id ||
      defaultCompany;
    const defaultSector = holdings.length % 2 === 1 ? "Financials" : "IT";
    setHoldings((prev) => [
      ...prev,
      {
        id: nextHoldingId,
        company_id: fallbackCompany,
        sector: defaultSector,
        notional_inr: "250",
      },
    ]);
    setNextHoldingId((n) => n + 1);
  }

  function removeHolding(id: number) {
    setHoldings((prev) => (prev.length > 1 ? prev.filter((h) => h.id !== id) : prev));
  }

  function loadExamplePortfolio() {
    const first = companies[0]?.company_id || defaultCompany;
    const second = companies[1]?.company_id;
    const example: DraftHolding[] = [
      { id: nextHoldingId, company_id: first, sector: "IT", notional_inr: "350" },
    ];
    let bump = 1;
    if (second) {
      example.push({
        id: nextHoldingId + bump,
        company_id: second,
        sector: "Financials",
        notional_inr: "250",
      });
      bump += 1;
    }
    setHoldings(example);
    setNextHoldingId((n) => n + bump);
    setTotalCapital("1000");
    setMarketShockPct("-10");
  }

  async function runSimulation(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setErrorMsg(null);
    try {
      const res = await clientApiFetch<PaperRiskResponse>("/api/risk/simulate", {
        paper_simulation_only: true,
        as_of: asOf || null,
        cutoff_mode: "replay",
        total_capital_inr: totalCapital,
        holdings: holdings.map((h) => ({
          company_id: h.company_id,
          label:
            companies.find((c) => c.company_id === h.company_id)?.display_name ||
            h.company_id,
          sector: h.sector,
          notional_inr: h.notional_inr,
        })),
        limits: {
          max_single_position_pct: maxSinglePct,
          max_sector_exposure_pct: maxSectorPct,
          max_gross_exposure_pct: "100",
          min_cash_buffer_pct: minCashPct,
          max_holding_volatility_pct: maxVolPct || null,
        },
        scenario: {
          scenario_id: "paper-risk-ui",
          name: scenarioName,
          market_shock_pct: marketShockPct,
          definition_note: definitionNote,
        },
      });
      setResult(res);
    } catch (err) {
      setErrorMsg(
        err instanceof Error
          ? err.message
          : "Paper portfolio simulation failed.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <WorkspaceShell
      currentRoute="/risk"
      routeLabel="Risk Lab"
      modeLabel="PAPER SIMULATION"
      backendLabel={backendConnected ? "Live API connected" : "Backend offline"}
      skipLabel="Skip to Risk Laboratory"
    >
      <div id="main-content" tabIndex={-1} className="page-body">
        <header className="page-header">
          <div>
            <p className="kicker">PAPER SIMULATION · Educational paper portfolio only</p>
            <h1>Risk Laboratory</h1>
            <p className="muted">
              Evaluate hypothetical paper holdings against position, sector, cash buffer, and volatility constraints under deterministic stress assumptions. Excludes brokerage, order execution, and advice.
            </p>
          </div>
          {backendConnected && (
            <button
              type="button"
              className="secondary-btn"
              onClick={loadExamplePortfolio}
              disabled={busy}
            >
              <Sparkles size={14} /> Load example holdings
            </button>
          )}
        </header>

        {!backendConnected ? (
          <div className="alert-box error" role="alert">
            <strong className="rejected">Research API unavailable: </strong>
            {backendError || "Start the FastAPI backend to evaluate paper portfolio stress scenarios."}
          </div>
        ) : (
          <>
            {backendError && (
              <div className="alert-box error" role="alert">
                <strong className="rejected">Initial data warning: </strong>
                {backendError}
              </div>
            )}
            <form onSubmit={runSimulation} className="control-bar">
              {holdings.map((h, idx) => (
                <div
                  key={h.id}
                  className="control-bar"
                  style={{ width: "100%", padding: 0, border: "none", margin: 0 }}
                >
                  <div className="field">
                    <label htmlFor={`r-company-${h.id}`}>
                      {holdings.length > 1 ? `Holding ${idx + 1}` : "Holding"}
                    </label>
                    <select
                      id={`r-company-${h.id}`}
                      value={h.company_id}
                      onChange={(e) =>
                        updateHolding(h.id, { company_id: e.target.value })
                      }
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
                    <label htmlFor={`r-notional-${h.id}`}>Paper notional (₹)</label>
                    <input
                      id={`r-notional-${h.id}`}
                      type="number"
                      step="0.01"
                      value={h.notional_inr}
                      onChange={(e) =>
                        updateHolding(h.id, { notional_inr: e.target.value })
                      }
                      required
                    />
                  </div>
                  <div className="field">
                    <label htmlFor={`r-sector-${h.id}`}>Sector</label>
                    <input
                      id={`r-sector-${h.id}`}
                      value={h.sector}
                      onChange={(e) =>
                        updateHolding(h.id, { sector: e.target.value })
                      }
                      required
                    />
                  </div>
                  {holdings.length > 1 && (
                    <button
                      type="button"
                      className="secondary-btn"
                      aria-label={`Remove holding ${idx + 1}`}
                      onClick={() => removeHolding(h.id)}
                      disabled={busy}
                    >
                      <Trash2 size={14} /> Remove
                    </button>
                  )}
                </div>
              ))}
              <button
                type="button"
                className="secondary-btn"
                onClick={addHolding}
                disabled={busy}
              >
                <Plus size={14} /> Add holding
              </button>
              <div className="field">
                <label htmlFor="r-date">As-of date</label>
                <input
                  id="r-date"
                  type="date"
                  value={asOf}
                  onChange={(e) => setAsOf(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="r-cap">Total capital (₹)</label>
                <input
                  id="r-cap"
                  type="number"
                  step="0.01"
                  value={totalCapital}
                  onChange={(e) => setTotalCapital(e.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="r-maxpos">Max position (%)</label>
                <input
                  id="r-maxpos"
                  type="number"
                  step="0.01"
                  value={maxSinglePct}
                  onChange={(e) => setMaxSinglePct(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="r-maxsec">Max sector (%)</label>
                <input
                  id="r-maxsec"
                  type="number"
                  step="0.01"
                  value={maxSectorPct}
                  onChange={(e) => setMaxSectorPct(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="r-mincash">Min cash (%)</label>
                <input
                  id="r-mincash"
                  type="number"
                  step="0.01"
                  value={minCashPct}
                  onChange={(e) => setMinCashPct(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="r-maxvol">Max vol (%)</label>
                <input
                  id="r-maxvol"
                  type="number"
                  step="0.01"
                  value={maxVolPct}
                  onChange={(e) => setMaxVolPct(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="r-shock">Market shock (%)</label>
                <input
                  id="r-shock"
                  type="number"
                  step="0.01"
                  value={marketShockPct}
                  onChange={(e) => setMarketShockPct(e.target.value)}
                  required
                />
              </div>
              <div className="field grow">
                <label htmlFor="r-note">Scenario assumption</label>
                <input
                  id="r-note"
                  value={definitionNote}
                  onChange={(e) => setDefinitionNote(e.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="r-name">Scenario label</label>
                <input
                  id="r-name"
                  value={scenarioName}
                  onChange={(e) => setScenarioName(e.target.value)}
                  required
                />
              </div>
              <button type="submit" className="apply" disabled={busy}>
                <Play size={14} /> {busy ? "Simulating…" : "Simulate stress"}
              </button>
            </form>

            {busy && (
              <div className="alert-box" role="status">
                Running paper portfolio stress simulation…
              </div>
            )}

            {errorMsg && (
              <div className="alert-box error" role="alert">
                {errorMsg}
              </div>
            )}

            {result && (
              <div className="panel-grid">
                <section className="card" aria-label="Simulation summary">
                  <p className="kicker">
                    {result.mode} · {result.status}
                  </p>
                  <h2>{result.scenario_name}</h2>
                  {result.unavailable_reason ? (
                    <p className="rejected">{result.unavailable_reason}</p>
                  ) : (
                    <dl className="meta">
                      <div>
                        <dt>Total stressed P&amp;L</dt>
                        <dd className="mono">
                          ₹{result.total_stressed_pnl_inr} (
                          {result.portfolio_stressed_return_pct}%)
                        </dd>
                      </div>
                      <div>
                        <dt>Gross exposure</dt>
                        <dd className="mono">
                          ₹{result.gross_exposure_inr} ({result.gross_exposure_pct}%)
                        </dd>
                      </div>
                      <div>
                        <dt>Cash buffer</dt>
                        <dd className="mono">{result.cash_buffer_pct}%</dd>
                      </div>
                      {Object.keys(result.sector_exposures_pct || {}).length > 0 && (
                        <div>
                          <dt>Sector exposures</dt>
                          <dd className="mono">
                            {Object.entries(result.sector_exposures_pct)
                              .map(([sec, pct]) => `${sec}: ${pct}%`)
                              .join(" · ")}
                          </dd>
                        </div>
                      )}
                    </dl>
                  )}
                </section>

                <section className="card" aria-label="Constraint violations">
                  <p className="kicker">Paper limit checks</p>
                  <h2>
                    Violations ({result.violations.length})
                  </h2>
                  {result.violations.length ? (
                    <ul className="stage-list">
                      {result.violations.map((v, idx) => (
                        <li key={`${v.rule}-${idx}`} className="stage-item">
                          <span className="review mono">{v.rule}</span>
                          <span>{v.detail}</span>
                          <span className="mono muted">
                            {v.actual_value}% &gt; {v.limit_value}%
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="supported">No limit violations in this paper configuration.</p>
                  )}
                </section>
              </div>
            )}

            {result && result.holding_results.length > 0 && (
              <section className="card" style={{ marginTop: 22 }} aria-label="Holding stress details">
                <h2>Holding-level paper stress</h2>
                <div
                  className="data-table-wrap"
                  tabIndex={0}
                  role="region"
                  aria-label="Holding stress table"
                >
                  <table className="data-table">
                    <caption>Holding-level paper portfolio stress and volatility checks</caption>
                    <thead>
                      <tr>
                        <th scope="col">Holding</th>
                        <th scope="col">Sector</th>
                        <th scope="col" className="num">Weight</th>
                        <th scope="col" className="num">Shock</th>
                        <th scope="col" className="num">Stressed P&amp;L</th>
                        <th scope="col" className="num">Stressed value</th>
                        <th scope="col">Volatility check</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.holding_results.map((h, idx) => (
                        <tr key={`${h.company_id}-${idx}`}>
                          <td>
                            <strong>{h.label}</strong>
                          </td>
                          <td>{h.sector}</td>
                          <td className="num">{h.weight_pct}%</td>
                          <td className="num">{h.applied_shock_pct}%</td>
                          <td className="num">₹{h.stressed_pnl_inr}</td>
                          <td className="num">₹{h.stressed_value_inr}</td>
                          <td className="mono">
                            {h.historical_volatility_pct !== null
                              ? `${h.historical_volatility_pct}% (${h.volatility_status})`
                              : h.volatility_status}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
          </>
        )}
      </div>
    </WorkspaceShell>
  );
}
