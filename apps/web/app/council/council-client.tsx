"use client";

import { useEffect, useRef, useState } from "react";
import { Play, RefreshCw, RotateCcw } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { WorkspaceShell } from "@/components/workspace-shell";
import {
  clientApiFetch,
  type CompanySummary,
  type ResearchRunDetailResponse,
  type ResearchRunSummary,
  type RunEventRecord,
} from "@/lib/sentra-api";
import { consumeRunEventsStream } from "@/lib/sse-client";

interface CouncilClientProps {
  backendConnected: boolean;
  backendError: string | null;
  companies: CompanySummary[];
  runs: ResearchRunSummary[];
  initialCompany?: string;
  initialDetail: ResearchRunDetailResponse | null;
  defaultDate: string;
}

export function CouncilClient({
  backendConnected,
  backendError,
  companies,
  runs,
  initialCompany = "",
  initialDetail,
  defaultDate,
}: CouncilClientProps) {
  const router = useRouter();
  const [detail, setDetail] = useState<ResearchRunDetailResponse | null>(
    initialDetail,
  );
  const [events, setEvents] = useState<RunEventRecord[]>(
    initialDetail?.events ?? [],
  );
  const [companyId, setCompanyId] = useState(
    initialCompany ||
      initialDetail?.run.company_id ||
      companies[0]?.company_id ||
      "",
  );
  const [asOf, setAsOf] = useState(initialDetail?.run.as_of ?? defaultDate);
  const [question, setQuestion] = useState(
    initialDetail?.run.question ??
      "How did revenue change, and did profitability improve?",
  );
  const [scope, setScope] = useState<"Consolidated" | "Standalone">(
    initialDetail?.run.reporting_scope === "Standalone"
      ? "Standalone"
      : "Consolidated",
  );
  const [cutoffMode, setCutoffMode] = useState<"replay" | "public">(
    initialDetail?.run.cutoff_mode ?? "replay",
  );
  const [providerMode, setProviderMode] = useState<
    "auto" | "fixture_only" | "live_required"
  >("auto");
  const [stopAfterStage, setStopAfterStage] = useState<
    "" | "bull" | "bear" | "skeptic" | "judge"
  >("");
  const [busy, setBusy] = useState(false);
  const [streamStatus, setStreamStatus] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(() => {
    if (
      initialDetail &&
      (initialDetail.run.status === "failed" ||
        initialDetail.run.status === "insufficient_evidence")
    ) {
      return (
        initialDetail.run.error_message ||
        `Run ended with ${initialDetail.run.status} (${initialDetail.run.error_code ?? "unknown"}).`
      );
    }
    return null;
  });
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  async function followRunStream(runId: string, afterSequence: number) {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    await consumeRunEventsStream({
      runId,
      initialLastSequence: afterSequence,
      signal: controller.signal,
      onEvent: (ev) => {
        setEvents((prev) =>
          prev.some((item) => item.sequence === ev.sequence)
            ? prev
            : [...prev, ev],
        );
      },
      onReconnect: (seq, attempt) => {
        setStreamStatus(
          `SSE dropped — reconnecting with Last-Event-ID: ${seq} (attempt ${attempt})…`,
        );
      },
      onComplete: (done) => {
        setStreamStatus(
          `Run ${done.run_id} stream finished with status "${done.status}" at sequence #${done.last_sequence}.`,
        );
      },
    });

    const latest = await clientApiFetch<ResearchRunDetailResponse>(
      `/api/research/runs/${encodeURIComponent(runId)}`,
    );
    setDetail(latest);
    setEvents(latest.events);
    if (latest.run.status === "failed" || latest.run.status === "insufficient_evidence") {
      setErrorMsg(
        latest.run.error_message ||
          `Run ended with ${latest.run.status} (${latest.run.error_code ?? "unknown"}).`,
      );
    }
    router.refresh();
  }

  async function handleStartRun(e: React.FormEvent) {
    e.preventDefault();
    if (!companyId || busy) return;
    setBusy(true);
    setErrorMsg(null);
    setEvents([]);
    setStreamStatus("Starting Council run…");
    try {
      const started = await clientApiFetch<ResearchRunDetailResponse>(
        "/api/research/runs",
        {
          company_id: companyId,
          question,
          as_of: asOf || null,
          cutoff_mode: cutoffMode,
          reporting_scope: scope,
          provider_mode: providerMode,
          stop_after_stage: stopAfterStage || null,
          async_execution: true,
        },
      );
      setDetail(started);
      setEvents(started.events);
      const lastSeq = started.events.at(-1)?.sequence ?? 0;
      setStreamStatus(`Connected to SSE stream for ${started.run.run_id}…`);
      await followRunStream(started.run.run_id, lastSeq);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setErrorMsg(
        err instanceof Error ? err.message : "Council run could not be started.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function handleResumeRun() {
    if (!detail || busy) return;
    setBusy(true);
    setErrorMsg(null);
    const lastSeq = events.at(-1)?.sequence ?? 0;
    setStreamStatus(`Resuming ${detail.run.run_id} from checkpoint…`);
    try {
      const resumed = await clientApiFetch<ResearchRunDetailResponse>(
        `/api/research/runs/${encodeURIComponent(detail.run.run_id)}/resume?async_execution=true`,
        {},
      );
      setDetail(resumed);
      setEvents(resumed.events);
      await followRunStream(detail.run.run_id, lastSeq);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to resume run.");
    } finally {
      setBusy(false);
    }
  }

  async function handleReconnectStream() {
    if (!detail || busy) return;
    setBusy(true);
    setErrorMsg(null);
    const lastSeq = events.at(-1)?.sequence ?? 0;
    setStreamStatus(`Replaying SSE stream after sequence #${lastSeq}…`);
    try {
      await followRunStream(detail.run.run_id, lastSeq);
    } catch (err) {
      setErrorMsg(
        err instanceof Error ? err.message : "Failed to reconnect SSE stream.",
      );
    } finally {
      setBusy(false);
    }
  }

  const dataMode =
    detail?.report?.data_mode ??
    detail?.source_snapshot?.data_mode ??
    "DEMO DATA";

  const roleStages = (
    [
      ["bull", "analyst_bull_completed"],
      ["bear", "analyst_bear_completed"],
      ["skeptic", "analyst_skeptic_completed"],
      ["judge", "judge_synthesized"],
    ] as const
  ).map(([role, stageName]) => {
    const done = events.some((ev) => ev.stage === stageName);
    const failed = detail?.checkpoint_state?.failed_role === role;
    return {
      role,
      status: failed ? "failed" : done ? "submitted" : busy ? "running" : "pending",
    };
  });

  return (
    <WorkspaceShell
      currentRoute="/council"
      routeLabel="AI Council"
      modeLabel={dataMode}
      backendLabel={backendConnected ? "Live API connected" : "Backend offline"}
      skipLabel="Skip to AI Council"
    >
      <div id="main-content" tabIndex={-1} className="page-body">
        <header className="page-header">
          <div>
            <p className="kicker">Multi-role synthesis & checkpoints</p>
            <h1>AI Council</h1>
            <p className="muted">
              Bull, Bear, and Skeptic inspect the same eligible pre-cutoff evidence bundle and deterministic Quant receipt before Judge synthesis and Verifier gating.
            </p>
          </div>
          {runs.length > 0 && (
            <form method="get" action="/council" style={{ display: "flex", gap: 8, alignItems: "end" }}>
              <label style={{ display: "grid", gap: 4, fontSize: 12, color: "var(--muted)" }}>
                Saved run
                <select
                  name="run"
                  value={detail?.run.run_id ?? ""}
                  onChange={(e) => {
                    if (e.target.value) {
                      router.push(`/council?run=${encodeURIComponent(e.target.value)}`);
                    }
                  }}
                >
                  {runs.map((r) => (
                    <option key={r.run_id} value={r.run_id}>
                      {r.company_id} · {r.as_of || "latest"} · {r.status} · {r.run_id}
                    </option>
                  ))}
                </select>
              </label>
              <button type="submit" className="secondary-btn">
                Load run
              </button>
            </form>
          )}
        </header>

        {!backendConnected ? (
          <div className="alert-box error" role="alert">
            <strong className="rejected">Research API unavailable: </strong>
            {backendError || "Start the FastAPI backend to run or inspect Council runs."}
          </div>
        ) : (
          <>
            <form onSubmit={handleStartRun} className="control-bar">
              <div className="field">
                <label htmlFor="c-company">Company</label>
                <select
                  id="c-company"
                  value={companyId}
                  onChange={(e) => setCompanyId(e.target.value)}
                  required
                >
                  {companies.length ? (
                    companies.map((c) => (
                      <option key={c.company_id} value={c.company_id}>
                        {c.display_name} ({c.company_id})
                      </option>
                    ))
                  ) : (
                    <option value="">No companies imported</option>
                  )}
                </select>
              </div>
              <div className="field">
                <label htmlFor="c-date">As-of date</label>
                <input
                  id="c-date"
                  type="date"
                  value={asOf}
                  onChange={(e) => setAsOf(e.target.value)}
                />
              </div>
              <div className="field grow">
                <label htmlFor="c-question">Question</label>
                <input
                  id="c-question"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="c-scope">Scope</label>
                <select
                  id="c-scope"
                  value={scope}
                  onChange={(e) =>
                    setScope(e.target.value as "Consolidated" | "Standalone")
                  }
                >
                  <option value="Consolidated">Consolidated</option>
                  <option value="Standalone">Standalone</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="c-cutoff">Cutoff mode</label>
                <select
                  id="c-cutoff"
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
                <label htmlFor="c-provider">Provider</label>
                <select
                  id="c-provider"
                  value={providerMode}
                  onChange={(e) =>
                    setProviderMode(
                      e.target.value as
                        | "auto"
                        | "fixture_only"
                        | "live_required",
                    )
                  }
                >
                  <option value="auto">auto</option>
                  <option value="fixture_only">fixture_only</option>
                  <option value="live_required">live_required</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="c-stop">Pause checkpoint</label>
                <select
                  id="c-stop"
                  value={stopAfterStage}
                  onChange={(e) =>
                    setStopAfterStage(
                      e.target.value as
                        | ""
                        | "bull"
                        | "bear"
                        | "skeptic"
                        | "judge",
                    )
                  }
                >
                  <option value="">Run to completion</option>
                  <option value="bull">Pause after bull</option>
                  <option value="bear">Pause after bear</option>
                  <option value="skeptic">Pause after skeptic</option>
                  <option value="judge">Pause after judge</option>
                </select>
              </div>
              <button
                type="submit"
                className="apply"
                disabled={busy || !companyId}
              >
                <Play size={14} />
                {busy ? "Running…" : "Start Council run"}
              </button>
            </form>

            {streamStatus && (
              <p className="muted" role="status" style={{ marginTop: 12 }}>
                {streamStatus}
              </p>
            )}

            {errorMsg && (
              <div className="alert-box error" role="alert">
                <strong className="rejected">Run failure: </strong>
                {errorMsg}
              </div>
            )}

            {detail ? (
              <>
                <div className="panel-grid">
                  <section className="card" aria-label="Run summary">
                    <p className="kicker">Run {detail.run.run_id}</p>
                    <h2>
                      Status:{" "}
                      <span
                        className={
                          detail.run.status === "published"
                            ? "supported"
                            : detail.run.status === "failed"
                              ? "rejected"
                              : "review"
                        }
                      >
                        {detail.run.status}
                      </span>
                    </h2>
                    <dl className="meta">
                      <div>
                        <dt>Company</dt>
                        <dd>{detail.run.company_id}</dd>
                      </div>
                      <div>
                        <dt>As-of / mode</dt>
                        <dd>
                          {detail.run.as_of || "Latest"} ({detail.run.cutoff_mode})
                        </dd>
                      </div>
                      <div>
                        <dt>Reporting scope</dt>
                        <dd>{detail.run.reporting_scope}</dd>
                      </div>
                      {detail.model_metadata && (
                        <>
                          <div>
                            <dt>Execution mode</dt>
                            <dd>{detail.model_metadata.execution_mode}</dd>
                          </div>
                          <div>
                            <dt>Provider / model</dt>
                            <dd>
                              {detail.model_metadata.provider_id} /{" "}
                              {detail.model_metadata.model_id}
                            </dd>
                          </div>
                          <div>
                            <dt>Calls / revisions</dt>
                            <dd>
                              {detail.model_metadata.calls_used} /{" "}
                              {detail.model_metadata.call_budget} (revisions:{" "}
                              {detail.model_metadata.revisions_used})
                            </dd>
                          </div>
                        </>
                      )}
                    </dl>
                    <div
                      style={{
                        display: "flex",
                        flexWrap: "wrap",
                        gap: 10,
                        marginTop: 14,
                      }}
                    >
                      {detail.run.status === "paused" && (
                        <button
                          type="button"
                          className="apply"
                          onClick={handleResumeRun}
                          disabled={busy}
                        >
                          <RotateCcw size={14} /> Resume checkpoint
                        </button>
                      )}
                      <button
                        type="button"
                        className="secondary-btn"
                        onClick={handleReconnectStream}
                        disabled={busy}
                      >
                        <RefreshCw size={14} /> Reconnect SSE
                      </button>
                      {detail.report && (
                        <Link
                          href={`/?company=${encodeURIComponent(detail.run.company_id)}&date=${encodeURIComponent(detail.run.as_of || defaultDate)}&runId=${encodeURIComponent(detail.run.run_id)}`}
                          className="secondary-btn"
                        >
                          Open in Research Desk
                        </Link>
                      )}
                      {detail.report && (
                        <Link
                          href={`/shocklab?report=${encodeURIComponent(detail.report.report_id)}`}
                          className="secondary-btn"
                        >
                          Open in ShockLab
                        </Link>
                      )}
                    </div>
                  </section>

                  <section className="card" aria-label="Judge synthesis">
                    <p className="kicker">Judge synthesis & Quant receipt</p>
                    <h2>Conclusion & disagreement</h2>
                    {detail.judge_synthesis ? (
                      <>
                        <p>{detail.judge_synthesis.executive_summary}</p>
                        <p className="muted" style={{ marginTop: 8 }}>
                          {detail.judge_synthesis.disagreement_summary}
                        </p>
                      </>
                    ) : (
                      <p className="muted">
                        Judge synthesis has not completed yet.
                      </p>
                    )}
                    {detail.growth_calculation && (
                      <div className="formula" style={{ marginTop: 12 }}>
                        <strong>
                          {detail.growth_calculation.status === "computed"
                            ? `${detail.growth_calculation.percentage_change}% (${detail.growth_calculation.previous_value} → ${detail.growth_calculation.current_value} ${detail.growth_calculation.unit})`
                            : detail.growth_calculation.unavailable_reason ||
                              "Growth unavailable"}
                        </strong>
                      </div>
                    )}
                    {detail.source_snapshot && (
                      <p className="mono muted" style={{ marginTop: 10, fontSize: 12 }}>
                        Eligible docs: {detail.source_snapshot.eligible_document_ids.length} ·
                        Independent origins: {detail.source_snapshot.independent_origin_count} ·
                        Quarantined excluded: {detail.source_snapshot.excluded_quarantined_ids.length} ·
                        Post-cutoff excluded: {detail.source_snapshot.excluded_cutoff_count}
                      </p>
                    )}
                  </section>
                </div>

                <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 12 }}>
                  {roleStages.map((r) => (
                    <span
                      key={r.role}
                      className={`vintage-pill ${
                        r.status === "failed"
                          ? "err"
                          : r.status === "running"
                            ? "warn"
                            : ""
                      }`}
                    >
                      {r.role}: {r.status}
                    </span>
                  ))}
                </div>

                <h2 style={{ marginTop: 24 }}>Analyst arguments</h2>
                {detail.arguments.length ? (
                  <div className="panel-grid">
                    {detail.arguments.map((arg, idx) => (
                      <article key={arg.role} className="card">
                        <details open={idx === 0 || arg.status === "failed"}>
                          <summary
                            style={{ cursor: "pointer", listStyle: "none" }}
                          >
                            <p className="kicker">
                              {arg.role.toUpperCase()} ·{" "}
                              <span
                                className={
                                  arg.status === "failed" ? "rejected" : "supported"
                                }
                              >
                                {arg.status}
                              </span>
                            </p>
                            <h3>{arg.stance_summary}</h3>
                          </summary>
                          <p style={{ marginTop: 8 }}>{arg.argument}</p>
                          {arg.counterargument && (
                            <p className="muted" style={{ marginTop: 8 }}>
                              <strong>Counterargument:</strong> {arg.counterargument}
                            </p>
                          )}
                          {arg.assumptions.length > 0 && (
                            <p className="muted" style={{ marginTop: 6 }}>
                              <strong>Assumptions:</strong>{" "}
                              {arg.assumptions.join(" ")}
                            </p>
                          )}
                          {arg.open_questions.length > 0 && (
                            <p className="muted" style={{ marginTop: 6 }}>
                              <strong>Open questions:</strong>{" "}
                              {arg.open_questions.join(" ")}
                            </p>
                          )}
                          <p className="mono muted" style={{ marginTop: 8, fontSize: 12 }}>
                            Facts: {arg.evidence_fact_ids.join(", ") || "none"} ·
                            Passages: {arg.evidence_passage_ids.join(", ") || "none"}
                          </p>
                        </details>
                      </article>
                    ))}
                  </div>
                ) : (
                  <p className="muted">No analyst arguments persisted yet.</p>
                )}

                <h2 style={{ marginTop: 28 }}>Persisted SSE event timeline</h2>
                <ol className="stage-list" aria-label="Persisted run events">
                  {events.map((ev) => (
                    <li key={ev.event_id} className="stage-item">
                      <span className="mono">#{ev.sequence}</span>
                      <span>
                        <strong>{ev.stage}</strong> · {ev.detail}
                      </span>
                      <span className="mono muted">{ev.status}</span>
                    </li>
                  ))}
                </ol>
              </>
            ) : (
              <p className="muted" style={{ marginTop: 20 }}>
                No Council runs recorded yet. Start one above.
              </p>
            )}
          </>
        )}
      </div>
    </WorkspaceShell>
  );
}
