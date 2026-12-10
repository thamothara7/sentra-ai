import Link from "next/link";
import { WorkspaceShell } from "@/components/workspace-shell";
import { todayIstDate } from "@/lib/research";
import { backendOfflineMessage } from "@/lib/sentra-api-server";
import {
  api,
  type Filing,
  type Run,
  type Snapshot,
  type EventRecord,
} from "./api";
import { ShockForm } from "./form";
import "./shocklab.css";

export const dynamic = "force-dynamic";

async function load(report?: string) {
  const { runs } = await api<{ runs: Run[] }>("/api/research/runs");
  const reports = runs.filter((run) => run.report_id);
  const selected = report
    ? reports.find((run) => run.report_id === report)
    : reports[0];
  if (!selected?.report_id) return { reports, selection: null };
  const root = "/api/vault/reports/" + encodeURIComponent(selected.report_id);
  const [versions, events, company] = await Promise.all([
    api<Snapshot[]>(root + "/versions"),
    api<EventRecord[]>(root + "/events"),
    api<{ documents: Filing[] }>(
      "/api/companies/" + encodeURIComponent(selected.company_id),
    ),
  ]);
  return {
    reports,
    selection: {
      id: selected.report_id,
      versions,
      events,
      filings: company.documents,
    },
  };
}

export default async function ShockLab({
  searchParams,
}: {
  searchParams: Promise<{ report?: string }>;
}) {
  const { report } = await searchParams;
  const result = await load(report).catch((err) => ({
    offline: backendOfflineMessage(err),
  }));
  const offlineError =
    result && "offline" in result ? result.offline : null;
  const loaded = result && !("offline" in result) ? result : null;
  const selected = loaded?.selection;
  const latest = selected?.versions.at(-1);
  const defaultDate = todayIstDate();

  return (
    <WorkspaceShell
      currentRoute="/shocklab"
      routeLabel="ShockLab"
      modeLabel={latest?.data_mode ?? "DEMO DATA"}
      backendLabel={loaded ? "Vault & ShockLab" : "Backend offline"}
      skipLabel="Skip to Market Shock Lab"
    >
      <div id="main-content" tabIndex={-1} className="shock-page">
        <Link className="text-action" href="/" style={{ marginTop: 0 }}>
          ← Research Desk
        </Link>
        <h1>Market Shock Lab</h1>
        {!loaded ? (
          <p role="alert">
            {offlineError ||
              "Research API unavailable. Check the backend connection and reload."}
          </p>
        ) : (
          <>
            {loaded.reports.length > 0 && (
              <form className="shock-select">
                <label>
                  Published report
                  <select name="report" defaultValue={selected?.id}>
                    {loaded.reports.map((run) => (
                      <option key={run.report_id} value={run.report_id!}>
                        {run.company_id} · {run.as_of || "Latest"} ·{" "}
                        {run.report_id}
                      </option>
                    ))}
                  </select>
                </label>
                <button className="apply">Open</button>
              </form>
            )}
            {selected && latest ? (
              <>
                <p className="kicker">
                  {latest.company_id} · {latest.data_mode}
                </p>
                <h2>{latest.question}</h2>
                <div className="shock-grid">
                  <section>
                    <ShockForm
                      key={selected.id}
                      reportId={selected.id}
                      company={latest.company_id}
                      version={latest.version}
                      defaultDate={defaultDate}
                      filings={selected.filings.filter(
                        (f) =>
                          !["unverified_note", "paper_scenario"].includes(
                            f.filing_type,
                          ),
                      )}
                    />
                    <h2>Report versions</h2>
                    {[...selected.versions].reverse().map((v) => (
                      <details key={v.version}>
                        <summary>
                          v{v.version} · {v.as_of || "Latest at publication"} ·{" "}
                          {v.data_mode}
                        </summary>
                        {v.accepted_claims.map((c) => (
                          <p key={c.claim_id}>{c.candidate.statement}</p>
                        ))}
                        {v.source_document_ids.map((id) => {
                          const source = selected.filings.find(
                            (filing) => filing.document_version_id === id,
                          );
                          return (
                            <p key={id}>
                              {source
                                ? `${source.title} · ${source.version_label} · ${source.provider}`
                                : id}
                            </p>
                          );
                        })}
                        <p className="muted">Cited operands</p>
                        <code>
                          {v.growth_calculation.previous_fact_id}
                          <br />
                          {v.growth_calculation.current_fact_id}
                        </code>
                      </details>
                    ))}
                  </section>
                  <section aria-label="Event history">
                    <h2>Event history</h2>
                    {!selected.events.length && (
                      <p className="muted">
                        No events recorded for this report.
                      </p>
                    )}
                    {[...selected.events].reverse().map((e) => (
                      <article key={e.event_id}>
                        <h3>
                          {e.outcome} · v{e.parent_version}
                          {e.new_version && ` → v${e.new_version}`}
                        </h3>
                        <p>{e.reason}</p>
                        {e.rerun_scope && e.rerun_scope !== "none" && (
                          <p className="mono muted" style={{ fontSize: 12 }}>
                            Rerun scope: {e.rerun_scope}
                            {e.rerun_scope === "full_rerun_required" && (
                              <>
                                {" · "}
                                <Link
                                  href={`/council?company=${encodeURIComponent(latest.company_id)}`}
                                  className="text-action"
                                  style={{ display: "inline-flex", marginTop: 0 }}
                                >
                                  Re-run Council
                                </Link>
                              </>
                            )}
                          </p>
                        )}
                        {e.after && e.before && (
                          <table className="cells">
                            <caption>Revision comparison</caption>
                            <thead>
                              <tr>
                                <th>Finding</th>
                                <th>v{e.parent_version}</th>
                                <th>v{e.new_version}</th>
                              </tr>
                            </thead>
                            <tbody>
                              <tr>
                                <th>
                                  {e.after.previous_period} revenue (
                                  {e.after.unit})
                                </th>
                                <td>{e.before.previous_value}</td>
                                <td>{e.after.previous_value}</td>
                              </tr>
                              <tr>
                                <th>
                                  {e.after.current_period} revenue (
                                  {e.after.unit})
                                </th>
                                <td>{e.before.current_value}</td>
                                <td>{e.after.current_value}</td>
                              </tr>
                              <tr>
                                <th>Growth (%)</th>
                                <td>{e.before.percentage_change}</td>
                                <td>{e.after.percentage_change}</td>
                              </tr>
                            </tbody>
                          </table>
                        )}
                        {e.change_percentage_points !== null && (
                          <p>{e.change_percentage_points} percentage points</p>
                        )}
                        {e.scenario && (
                          <p>
                            {e.scenario.scenario.definition_note} · Assumed
                            change {e.scenario.scenario.market_shock_pct}%
                          </p>
                        )}
                        {e.simulation && (
                          <p>
                            <strong>{e.simulation.mode}</strong> ·{" "}
                            {e.simulation.unavailable_reason ||
                              `Stress P&L ₹${e.simulation.total_stressed_pnl_inr}`}
                          </p>
                        )}
                        <details>
                          <summary>Audit record</summary>
                          <p>
                            Research cutoff {e.as_of} · Recorded{" "}
                            <time dateTime={e.created_at}>{e.created_at}</time>
                          </p>
                          <p>
                            {e.event_id} · {e.elapsed_ms} ms
                          </p>
                          {e.shield_decision && (
                            <p>
                              Shield · {e.shield_decision.decision} ·{" "}
                              {e.shield_decision.reason_code}
                              <br />
                              {e.shield_decision.document_version_id}
                            </p>
                          )}
                          {e.affected_claim_ids.length > 0 && (
                            <p>
                              Claim revision · {e.affected_claim_ids.join(", ")}{" "}
                              → {e.revised_claim_ids.join(", ")}
                            </p>
                          )}
                          {e.superseded_fact_ids &&
                            e.superseded_fact_ids.length > 0 && (
                              <p>
                                Superseded facts ·{" "}
                                {e.superseded_fact_ids.join(", ")}
                              </p>
                            )}
                          {e.corroborating_document_ids.length > 0 && (
                            <p>
                              Corroborating filings ·{" "}
                              {e.corroborating_document_ids.join(", ")}
                            </p>
                          )}
                        </details>
                      </article>
                    ))}
                  </section>
                </div>
              </>
            ) : (
              <p>
                {report
                  ? "Select an available published report."
                  : "Publish a research report in the backend to start a ShockLab session."}
              </p>
            )}
          </>
        )}
      </div>
    </WorkspaceShell>
  );
}
