"use client";

import { useState } from "react";
import { WorkspaceShell } from "@/components/workspace-shell";
import { timestampLabel } from "@/lib/research";
import {
  clientApiFetch,
  type ClaimGraphResponse,
  type CompanySummary,
  type EvidenceQueryResponse,
  type ShieldMetricsResponse,
  type SourceStatusResponse,
  type VerifierDecisionListResponse,
} from "@/lib/sentra-api";

interface EvidenceClientProps {
  backendConnected: boolean;
  backendError: string | null;
  companies: CompanySummary[];
  initialCompany: string;
  initialAsOf: string;
  initialEvidence: EvidenceQueryResponse | null;
  shieldMetrics: ShieldMetricsResponse | null;
  verifierList: VerifierDecisionListResponse | null;
  sourceStatus: SourceStatusResponse | null;
  initialGraph: ClaimGraphResponse | null;
}

export function EvidenceClient({
  backendConnected,
  backendError,
  companies,
  initialCompany,
  initialAsOf,
  initialEvidence,
  shieldMetrics,
  verifierList,
  sourceStatus,
  initialGraph,
}: EvidenceClientProps) {
  const [selectedClaimId, setSelectedClaimId] = useState(
    initialGraph?.claim_id ?? verifierList?.decisions[0]?.claim_id ?? "",
  );
  const [graph, setGraph] = useState<ClaimGraphResponse | null>(initialGraph);
  const [affectedClaims, setAffectedClaims] = useState<string[] | null>(null);
  const [affectedRoot, setAffectedRoot] = useState<string | null>(null);
  const [graphError, setGraphError] = useState<string | null>(null);
  const [loadingGraph, setLoadingGraph] = useState(false);

  async function inspectClaimGraph(claimId: string) {
    if (!claimId) return;
    setSelectedClaimId(claimId);
    setLoadingGraph(true);
    setGraphError(null);
    try {
      const res = await clientApiFetch<ClaimGraphResponse>(
        `/api/graph/claims/${encodeURIComponent(claimId)}`,
      );
      setGraph(res);
    } catch (err) {
      setGraphError(
        err instanceof Error ? err.message : "Failed to load claim graph.",
      );
      setGraph(null);
    } finally {
      setLoadingGraph(false);
    }
  }

  async function inspectAffected(nodeId: string) {
    setGraphError(null);
    try {
      const res = await clientApiFetch<{
        root_node_id: string;
        affected_claim_ids: string[];
      }>(`/api/graph/affected?node_id=${encodeURIComponent(nodeId)}`);
      setAffectedRoot(res.root_node_id);
      setAffectedClaims(res.affected_claim_ids);
    } catch (err) {
      setGraphError(
        err instanceof Error ? err.message : "Failed to traverse affected nodes.",
      );
    }
  }

  return (
    <WorkspaceShell
      currentRoute="/evidence"
      routeLabel="Evidence & Graph"
      modeLabel={
        sourceStatus?.genuine_documents_count
          ? sourceStatus.synthetic_documents_count
            ? "MIXED"
            : "GENUINE FILING"
          : "DEMO DATA"
      }
      backendLabel={backendConnected ? "Live API connected" : "Backend offline"}
      skipLabel="Skip to Evidence Explorer"
    >
      <div id="main-content" tabIndex={-1} className="page-body">
        <header className="page-header">
          <div>
            <p className="kicker">Atlas, Shield, Verifier & Graph</p>
            <h1>Evidence Explorer & Graph</h1>
            <p className="muted">
              Inspect point-in-time facts with exact locators, Shield eligibility and quarantine decisions, claim lineage edges, and provider status.
            </p>
          </div>
        </header>

        {!backendConnected ? (
          <div className="alert-box error" role="alert">
            <strong className="rejected">Research API unavailable: </strong>
            {backendError || "Start the FastAPI backend to inspect live evidence and Shield records."}
          </div>
        ) : (
          <>
            <form method="get" action="/evidence" className="control-bar">
              <div className="field">
                <label htmlFor="ev-company">Company</label>
                <select
                  id="ev-company"
                  name="company"
                  defaultValue={initialCompany}
                >
                  <option value="">All issuers</option>
                  {companies.map((c) => (
                    <option key={c.company_id} value={c.company_id}>
                      {c.display_name} ({c.company_id})
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="ev-date">As-of date</label>
                <input
                  id="ev-date"
                  type="date"
                  name="asOf"
                  defaultValue={initialAsOf}
                />
              </div>
              <button type="submit" className="apply">
                Filter evidence
              </button>
            </form>

            <section className="card" style={{ marginTop: 22 }} aria-label="Structured facts">
              <h2>Structured facts</h2>
              {initialEvidence ? (
                <>
                  <p className="mono muted" style={{ fontSize: 12 }}>
                    {initialEvidence.items.length} fact(s) · Excluded post-cutoff:{" "}
                    {initialEvidence.excluded_cutoff_count} · Excluded unknown pub time:{" "}
                    {initialEvidence.excluded_unknown_publication_count}
                  </p>
                  {initialEvidence.items.length > 0 ? (
                    <div
                      className="data-table-wrap"
                      tabIndex={0}
                      role="region"
                      aria-label="Structured facts table"
                    >
                      <table className="data-table">
                        <thead>
                          <tr>
                            <th>Metric</th>
                            <th>Period</th>
                            <th className="num">Value</th>
                            <th>Unit</th>
                            <th>Fact review</th>
                            <th>Locator</th>
                            <th>Document</th>
                            <th>Rights / Observed</th>
                          </tr>
                        </thead>
                        <tbody>
                          {initialEvidence.items.map(({ fact, document, data_mode }) => (
                            <tr key={fact.fact_id}>
                              <td>
                                <strong>{fact.metric_label}</strong>
                                <br />
                                <span className="mono muted">{fact.fact_id}</span>
                              </td>
                              <td>
                                {fact.period_label}
                                <br />
                                <span className="mono muted">{fact.period_end}</span>
                              </td>
                              <td className="num">{fact.value_decimal}</td>
                              <td>{fact.display_unit}</td>
                              <td>
                                {fact.is_hand_checked
                                  ? "Source cell checked"
                                  : document.is_synthetic
                                    ? "Demo candidate"
                                    : "Unreviewed candidate"}
                              </td>
                              <td className="mono">
                                p.{fact.locator.page} t.{fact.locator.table} ·{" "}
                                {fact.locator.row} / {fact.locator.column}
                              </td>
                              <td>
                                {document.title}
                                <br />
                                <span className="mono muted">
                                  {document.version_label} · {data_mode}
                                </span>
                              </td>
                              <td>
                                {fact.excerpt_restricted
                                  ? "Excerpt restricted"
                                  : "Excerpt allowed"}
                                <br />
                                <span className="muted">
                                  {timestampLabel(document.observed_at)}
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <p className="muted">
                      No facts matched the selected company and cutoff.
                    </p>
                  )}
                </>
              ) : (
                <p className="muted">Unable to query evidence facts.</p>
              )}
            </section>

            <section
              id="quarantine"
              className="card"
              style={{ marginTop: 22 }}
              aria-label="Shield decisions and quarantine"
            >
              <h2>Shield eligibility & quarantine queue</h2>
              {shieldMetrics ? (
                <>
                  <p className="mono muted" style={{ fontSize: 12 }}>
                    Total: {shieldMetrics.total_decisions} · Eligible:{" "}
                    {shieldMetrics.eligible_count} · Quarantined:{" "}
                    {shieldMetrics.quarantined_count} · Rejected:{" "}
                    {shieldMetrics.rejected_count} · Mistaken quarantines:{" "}
                    {shieldMetrics.mistaken_quarantines_count} · Mistaken acceptances:{" "}
                    {shieldMetrics.mistaken_acceptances_count}
                  </p>
                  <div
                    className="data-table-wrap"
                    tabIndex={0}
                    role="region"
                    aria-label="Shield decisions table"
                  >
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>Document version</th>
                          <th>Decision</th>
                          <th>Reason</th>
                          <th>Sentiment</th>
                          <th>Origin group</th>
                          <th>Review</th>
                        </tr>
                      </thead>
                      <tbody>
                        {shieldMetrics.decisions.map((d) => (
                          <tr key={d.decision_id}>
                            <td className="mono">{d.document_version_id}</td>
                            <td>
                              <span
                                className={
                                  d.decision === "eligible"
                                    ? "supported"
                                    : d.decision === "quarantined"
                                      ? "review"
                                      : "rejected"
                                }
                              >
                                {d.decision}
                              </span>
                            </td>
                            <td>
                              <strong>{d.reason_code}</strong>: {d.reason_detail}
                              {d.needed_corroboration && (
                                <div className="muted">
                                  Needed: {d.needed_corroboration}
                                </div>
                              )}
                            </td>
                            <td>{d.sentiment_polarity}</td>
                            <td className="mono">{d.origin_group_id}</td>
                            <td>{d.review_outcome}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </>
              ) : (
                <p className="muted">No Shield decisions recorded yet.</p>
              )}
            </section>

            <section className="card" style={{ marginTop: 22 }} aria-label="Evidence graph">
              <h2>Evidence Graph & claim dependencies</h2>
              {verifierList && verifierList.decisions.length > 0 ? (
                <div className="control-bar" style={{ marginTop: 10 }}>
                  <div className="field grow">
                    <label htmlFor="graph-claim">Verified claim</label>
                    <select
                      id="graph-claim"
                      value={selectedClaimId}
                      onChange={(e) => inspectClaimGraph(e.target.value)}
                    >
                      {verifierList.decisions.map((v) => (
                        <option key={v.decision_id} value={v.claim_id}>
                          {v.claim_id} ({v.status})
                        </option>
                      ))}
                    </select>
                  </div>
                  <button
                    type="button"
                    className="secondary-btn"
                    onClick={() => inspectClaimGraph(selectedClaimId)}
                    disabled={loadingGraph || !selectedClaimId}
                  >
                    {loadingGraph ? "Loading…" : "Inspect graph"}
                  </button>
                </div>
              ) : (
                <p className="muted">No verified claims in the Evidence Graph yet.</p>
              )}

              {graphError && (
                <div className="alert-box error" role="alert">
                  {graphError}
                </div>
              )}

              {graph && (
                <>
                  <p className="mono muted" style={{ marginTop: 12, fontSize: 12 }}>
                    Root: {graph.claim_node.node_id} — {graph.claim_node.label} ({graph.nodes.length} nodes, {graph.edges.length} edges)
                  </p>
                  <div
                    className="data-table-wrap"
                    tabIndex={0}
                    role="region"
                    aria-label="Evidence graph edges table"
                  >
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>From node</th>
                          <th>Edge type</th>
                          <th>To node</th>
                          <th>Traverse impact</th>
                        </tr>
                      </thead>
                      <tbody>
                        {graph.edges.map((edge) => (
                          <tr key={edge.edge_id}>
                            <td className="mono">{edge.from_node_id}</td>
                            <td>
                              <strong>{edge.edge_type}</strong>
                            </td>
                            <td className="mono">{edge.to_node_id}</td>
                            <td>
                              <button
                                type="button"
                                className="secondary-btn"
                                onClick={() => inspectAffected(edge.from_node_id)}
                              >
                                Check affected
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {affectedClaims && (
                    <div className="alert-box" role="status">
                      Impact traversal from <code className="mono">{affectedRoot}</code>:{" "}
                      {affectedClaims.length
                        ? affectedClaims.join(", ")
                        : "no downstream claims affected"}
                    </div>
                  )}
                </>
              )}
            </section>

            <section
              id="sources"
              className="card"
              style={{ marginTop: 22 }}
              aria-label="Provider status and source terms"
            >
              <h2>Provider status & source vintage</h2>
              {sourceStatus ? (
                <div
                  className="data-table-wrap"
                  tabIndex={0}
                  role="region"
                  aria-label="Provider status table"
                >
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Provider</th>
                        <th>Kind</th>
                        <th>Status</th>
                        <th>Error / detail</th>
                        <th>Terms summary</th>
                      </tr>
                    </thead>
                    <tbody>
                      {sourceStatus.providers.map((p) => (
                        <tr key={p.provider_id}>
                          <td>
                            <strong>{p.provider_name}</strong>
                            <br />
                            <span className="mono muted">{p.provider_id}</span>
                          </td>
                          <td>{p.provider_kind}</td>
                          <td>
                            <span
                              className={
                                p.status === "healthy"
                                  ? "supported"
                                  : p.status === "unavailable"
                                    ? "rejected"
                                    : "review"
                              }
                            >
                              {p.status}
                            </span>
                          </td>
                          <td>
                            {p.last_error_code && (
                              <strong className="mono">{p.last_error_code}: </strong>
                            )}
                            {p.last_error_message || "Ready"}
                          </td>
                          <td>{p.terms_summary}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="muted">Provider telemetry unavailable.</p>
              )}
            </section>
          </>
        )}
      </div>
    </WorkspaceShell>
  );
}
