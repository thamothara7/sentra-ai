"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { WorkspaceShell } from "@/components/workspace-shell";
import { timestampLabel } from "@/lib/research";
import {
  clientApiFetch,
  type ClaimGraphResponse,
  type CompanySummary,
  type EvidenceQueryResponse,
  type FactReviewResponse,
  type FinancialFactRecord,
  type ShieldDecisionRecord,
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
  initialQuery?: string;
  initialScope?: string;
  initialCutoffMode?: "replay" | "public";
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
  initialQuery = "",
  initialScope = "",
  initialCutoffMode = "replay",
  initialEvidence,
  shieldMetrics,
  verifierList,
  sourceStatus,
  initialGraph,
}: EvidenceClientProps) {
  const router = useRouter();
  const reviewTriggerRef = useRef<HTMLButtonElement | null>(null);
  const [selectedClaimId, setSelectedClaimId] = useState(
    initialGraph?.claim_id ?? verifierList?.decisions[0]?.claim_id ?? "",
  );
  const [graph, setGraph] = useState<ClaimGraphResponse | null>(initialGraph);
  const [affectedClaims, setAffectedClaims] = useState<string[] | null>(null);
  const [affectedRoot, setAffectedRoot] = useState<string | null>(null);
  const [graphError, setGraphError] = useState<string | null>(null);
  const [loadingGraph, setLoadingGraph] = useState(false);

  const [reviewFact, setReviewFact] = useState<FinancialFactRecord | null>(null);
  const [factOutcome, setFactOutcome] = useState<
    "confirmed_checked" | "rejected_candidate"
  >("confirmed_checked");
  const [factReviewer, setFactReviewer] = useState("analyst-reviewer");
  const [factNotes, setFactNotes] = useState("");
  const [factReviewMsg, setFactReviewMsg] = useState<string | null>(null);
  const [factReviewErr, setFactReviewErr] = useState<string | null>(null);
  const [reviewBusy, setReviewBusy] = useState(false);

  const [reviewShield, setReviewShield] = useState<ShieldDecisionRecord | null>(
    null,
  );
  const [shieldOutcome, setShieldOutcome] = useState("confirmed");
  const [shieldOverride, setShieldOverride] = useState("");
  const [shieldReviewer, setShieldReviewer] = useState("analyst-reviewer");
  const [shieldNotes, setShieldNotes] = useState("");
  const [shieldMsg, setShieldMsg] = useState<string | null>(null);
  const [shieldErr, setShieldErr] = useState<string | null>(null);

  async function submitFactReview(e: React.FormEvent) {
    e.preventDefault();
    if (!reviewFact || reviewBusy) return;
    setReviewBusy(true);
    setFactReviewErr(null);
    setFactReviewMsg(null);
    try {
      const res = await clientApiFetch<FactReviewResponse>(
        `/api/evidence/${encodeURIComponent(reviewFact.fact_id)}/review`,
        {
          review_outcome: factOutcome,
          expected_currency: reviewFact.currency,
          expected_unit_scale: reviewFact.unit_scale,
          reviewed_by: factReviewer,
          review_notes: factNotes,
        },
      );
      setFactReviewMsg(
        `Recorded ${res.review.review_outcome} (${res.review.review_id}) for ${res.fact.fact_id}.`,
      );
      setReviewFact(null);
      setFactNotes("");
      reviewTriggerRef.current?.focus();
      router.refresh();
    } catch (err) {
      setFactReviewErr(
        err instanceof Error ? err.message : "Fact review failed.",
      );
    } finally {
      setReviewBusy(false);
    }
  }

  async function submitShieldReview(e: React.FormEvent) {
    e.preventDefault();
    if (!reviewShield || reviewBusy) return;
    setReviewBusy(true);
    setShieldErr(null);
    setShieldMsg(null);
    try {
      const updated = await clientApiFetch<ShieldDecisionRecord>(
        `/api/shield/reviews/${encodeURIComponent(reviewShield.decision_id)}`,
        {
          review_outcome: shieldOutcome,
          reviewed_by: shieldReviewer,
          review_notes: shieldNotes,
          override_decision: shieldOverride || null,
        },
      );
      setShieldMsg(
        `Updated Shield decision ${updated.decision_id}: ${updated.decision} (${updated.review_outcome}).`,
      );
      setReviewShield(null);
      setShieldNotes("");
      reviewTriggerRef.current?.focus();
      router.refresh();
    } catch (err) {
      setShieldErr(
        err instanceof Error ? err.message : "Shield review failed.",
      );
    } finally {
      setReviewBusy(false);
    }
  }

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
            {backendError && (
              <div className="alert-box error" role="alert" style={{ marginBottom: 14 }}>
                {backendError}
              </div>
            )}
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
              <div className="field grow">
                <label htmlFor="ev-q">Search text / locator</label>
                <input
                  id="ev-q"
                  name="q"
                  placeholder="Metric, period, or passage keyword…"
                  defaultValue={initialQuery}
                />
              </div>
              <div className="field">
                <label htmlFor="ev-scope">Scope</label>
                <select
                  id="ev-scope"
                  name="scope"
                  defaultValue={initialScope}
                >
                  <option value="">All scopes</option>
                  <option value="Consolidated">Consolidated</option>
                  <option value="Standalone">Standalone</option>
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
              <div className="field">
                <label htmlFor="ev-cutoff">Cutoff mode</label>
                <select
                  id="ev-cutoff"
                  name="cutoffMode"
                  defaultValue={initialCutoffMode}
                >
                  <option value="replay">replay</option>
                  <option value="public">public</option>
                </select>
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
                    {initialEvidence.items.length} fact(s) · {initialEvidence.passages.length} passage(s) · Excluded post-cutoff:{" "}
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
                        <caption className="sr-only">
                          Filtered financial facts, locators, review status, and source rights
                        </caption>
                        <thead>
                          <tr>
                            <th scope="col">Metric</th>
                            <th scope="col">Period</th>
                            <th scope="col" className="num">Value</th>
                            <th scope="col">Unit</th>
                            <th scope="col">Fact review</th>
                            <th scope="col">Locator</th>
                            <th scope="col">Document</th>
                            <th scope="col">Rights / Observed</th>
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
                                <br />
                                <button
                                  type="button"
                                  className="secondary-btn"
                                  style={{ marginTop: 6, height: 30, fontSize: 12 }}
                                  onClick={(e) => {
                                    reviewTriggerRef.current = e.currentTarget;
                                    setReviewFact(fact);
                                    setFactOutcome(
                                      fact.is_hand_checked
                                        ? "rejected_candidate"
                                        : "confirmed_checked",
                                    );
                                    setFactReviewErr(null);
                                    requestAnimationFrame(() =>
                                      window.document
                                        .getElementById("fr-outcome")
                                        ?.focus(),
                                    );
                                  }}
                                >
                                  Review cell
                                </button>
                              </td>
                              <td className="mono">
                                p.{fact.locator.page} t.{fact.locator.table} ·{" "}
                                {fact.locator.row} / {fact.locator.column}
                                <br />
                                <span className="muted" style={{ fontSize: 11 }}>
                                  {fact.locator.excerpt}
                                </span>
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
                    <div className="muted">
                      <p>
                        No facts matched the selected filters
                        {initialCompany || initialQuery || initialAsOf || initialScope
                          ? ` (${[initialCompany, initialScope, initialAsOf, initialQuery].filter(Boolean).join(" · ")})`
                          : ""}
                        .
                      </p>
                      {(initialCompany || initialQuery || initialAsOf || initialScope) && (
                        <Link
                          href="/evidence"
                          className="text-action"
                          style={{ display: "inline-flex", marginTop: 6 }}
                        >
                          Clear evidence filters
                        </Link>
                      )}
                    </div>
                  )}
                  {initialEvidence.passages.length > 0 && (
                    <details className="cell-details" style={{ marginTop: 14 }}>
                      <summary>
                        Source passages ({initialEvidence.passages.length})
                      </summary>
                      <ul className="stage-list" style={{ marginTop: 10 }}>
                        {initialEvidence.passages.slice(0, 8).map((p) => (
                          <li key={p.passage_id} className="stage-item">
                            <span className="mono muted">
                              p.{p.page_number} · {p.section}
                            </span>
                            <span>{p.text_content}</span>
                            <span className="mono muted">
                              {p.excerpt_restricted ? "Restricted" : "Allowed"}
                            </span>
                          </li>
                        ))}
                      </ul>
                    </details>
                  )}
                  {factReviewMsg && (
                    <p className="supported" role="status" style={{ marginTop: 10 }}>
                      {factReviewMsg}
                    </p>
                  )}
                  {factReviewErr && (
                    <p className="alert-box error" role="alert">
                      {factReviewErr}
                    </p>
                  )}
                  {reviewFact && (
                    <form onSubmit={submitFactReview} className="control-bar">
                      <div className="field">
                        <label htmlFor="fr-outcome">
                          Audit {reviewFact.metric_label} ({reviewFact.period_label},{" "}
                          {reviewFact.currency} {reviewFact.unit_scale})
                        </label>
                        <select
                          id="fr-outcome"
                          value={factOutcome}
                          onChange={(e) =>
                            setFactOutcome(
                              e.target.value as
                                | "confirmed_checked"
                                | "rejected_candidate",
                            )
                          }
                        >
                          <option value="confirmed_checked">
                            Confirm cell &amp; units (promote)
                          </option>
                          <option value="rejected_candidate">
                            Mark unreviewed candidate
                          </option>
                        </select>
                      </div>
                      <div className="field">
                        <label htmlFor="fr-by">Reviewer</label>
                        <input
                          id="fr-by"
                          value={factReviewer}
                          onChange={(e) => setFactReviewer(e.target.value)}
                          required
                        />
                      </div>
                      <div className="field grow">
                        <label htmlFor="fr-notes">Verification notes</label>
                        <input
                          id="fr-notes"
                          placeholder="Verified against source page, row, column, and unit"
                          value={factNotes}
                          onChange={(e) => setFactNotes(e.target.value)}
                          required
                        />
                      </div>
                      <button type="submit" className="apply" disabled={reviewBusy}>
                        Save cell audit
                      </button>
                      <button
                        type="button"
                        className="secondary-btn"
                        onClick={() => setReviewFact(null)}
                      >
                        Cancel
                      </button>
                    </form>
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
                      <caption className="sr-only">
                        Shield eligibility, quarantine decisions, and reviewer audits
                      </caption>
                      <thead>
                        <tr>
                          <th scope="col">Document version</th>
                          <th scope="col">Decision</th>
                          <th scope="col">Reason</th>
                          <th scope="col">Sentiment</th>
                          <th scope="col">Origin group</th>
                          <th scope="col">Review</th>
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
                            <td>
                              {d.review_outcome}
                              <br />
                              <button
                                type="button"
                                className="secondary-btn"
                                style={{ marginTop: 6, height: 30, fontSize: 12 }}
                                onClick={(e) => {
                                  reviewTriggerRef.current = e.currentTarget;
                                  setReviewShield(d);
                                  setShieldOutcome(
                                    d.decision === "quarantined"
                                      ? "mistaken_quarantine"
                                      : "confirmed",
                                  );
                                  setShieldOverride("");
                                  setShieldErr(null);
                                  requestAnimationFrame(() =>
                                    document.getElementById("sr-outcome")?.focus(),
                                  );
                                }}
                              >
                                Record review
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {shieldMsg && (
                    <p className="supported" role="status" style={{ marginTop: 10 }}>
                      {shieldMsg}
                    </p>
                  )}
                  {shieldErr && (
                    <p className="alert-box error" role="alert">
                      {shieldErr}
                    </p>
                  )}
                  {reviewShield && (
                    <form onSubmit={submitShieldReview} className="control-bar">
                      <div className="field">
                        <label htmlFor="sr-outcome">
                          Audit {reviewShield.document_version_id}
                        </label>
                        <select
                          id="sr-outcome"
                          value={shieldOutcome}
                          onChange={(e) => setShieldOutcome(e.target.value)}
                        >
                          <option value="confirmed">confirmed</option>
                          <option value="mistaken_quarantine">
                            mistaken_quarantine
                          </option>
                          <option value="mistaken_acceptance">
                            mistaken_acceptance
                          </option>
                          <option value="mistaken_rejection">
                            mistaken_rejection
                          </option>
                        </select>
                      </div>
                      <div className="field">
                        <label htmlFor="sr-override">Override eligibility</label>
                        <select
                          id="sr-override"
                          value={shieldOverride}
                          onChange={(e) => setShieldOverride(e.target.value)}
                        >
                          <option value="">Keep ({reviewShield.decision})</option>
                          <option value="eligible">eligible</option>
                          <option value="quarantined">quarantined</option>
                          <option value="rejected">rejected</option>
                        </select>
                      </div>
                      <div className="field">
                        <label htmlFor="sr-by">Reviewer</label>
                        <input
                          id="sr-by"
                          value={shieldReviewer}
                          onChange={(e) => setShieldReviewer(e.target.value)}
                          required
                        />
                      </div>
                      <div className="field grow">
                        <label htmlFor="sr-notes">Audit notes</label>
                        <input
                          id="sr-notes"
                          placeholder="Reason for confirmation or override"
                          value={shieldNotes}
                          onChange={(e) => setShieldNotes(e.target.value)}
                          required
                        />
                      </div>
                      <button type="submit" className="apply" disabled={reviewBusy}>
                        Save Shield audit
                      </button>
                      <button
                        type="button"
                        className="secondary-btn"
                        onClick={() => setReviewShield(null)}
                      >
                        Cancel
                      </button>
                    </form>
                  )}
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

              {loadingGraph && (
                <p className="muted" role="status" style={{ marginTop: 8 }}>
                  Loading relationships for {selectedClaimId}…
                </p>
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
                  {graph.edges.length === 0 ? (
                    <p className="muted" style={{ marginTop: 8 }}>
                      Claim {graph.claim_id} currently has no recorded graph relationships.
                    </p>
                  ) : (
                    <div
                      className="data-table-wrap"
                      tabIndex={0}
                      role="region"
                      aria-label="Evidence graph edges table"
                    >
                      <table className="data-table">
                        <caption className="sr-only">
                          Typed Evidence Graph dependency edges for claim {graph.claim_id}
                        </caption>
                        <thead>
                          <tr>
                            <th scope="col">From node</th>
                            <th scope="col">Edge type</th>
                            <th scope="col">To node</th>
                            <th scope="col">Traverse impact</th>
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
                                onClick={() =>
                                  inspectAffected(
                                    edge.edge_type === "DERIVED_FROM"
                                      ? edge.to_node_id
                                      : edge.from_node_id,
                                  )
                                }
                              >
                                Check affected
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  )}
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
                    <caption className="sr-only">
                      Configured upstream source providers and last error telemetry
                    </caption>
                    <thead>
                      <tr>
                        <th scope="col">Provider</th>
                        <th scope="col">Kind</th>
                        <th scope="col">Status</th>
                        <th scope="col">Error / detail</th>
                        <th scope="col">Terms summary</th>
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
