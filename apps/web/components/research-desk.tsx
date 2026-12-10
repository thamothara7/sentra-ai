"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Play,
  RefreshCw,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Evidence } from "./evidence";
import {
  Report,
  SourceOverview,
  type ExplanationLanguage,
  type ReadingMode,
} from "./report";
import { WorkspaceShell, type ReportSectionLink } from "./workspace-shell";
import type { ResearchReport } from "@/lib/research";
import {
  clientApiFetch,
  type ResearchRunDetailResponse,
  type ResearchRunSummary,
  type RunEventRecord,
  type SourceStatusResponse,
} from "@/lib/sentra-api";
import { consumeRunEventsStream } from "@/lib/sse-client";

interface DeskProps {
  companies: readonly { id: string; name: string }[];
  company: string;
  date: string;
  scope: "Consolidated" | "Standalone";
  cutoffMode: "replay" | "public";
  report: ResearchReport | null;
  error: string | null;
  backendConnected: boolean;
  backendError: string | null;
  sourceStatus: SourceStatusResponse | null;
  activeRun: ResearchRunSummary | null;
  vaultLatestVersion: number;
}

const compactQuery = "(max-width: 1023px)";
function subscribeCompact(notify: () => void) {
  const media = window.matchMedia(compactQuery);
  media.addEventListener("change", notify);
  return () => media.removeEventListener("change", notify);
}

function subscribePrefs(notify: () => void) {
  window.addEventListener("storage", notify);
  window.addEventListener("sentra-prefs", notify);
  return () => {
    window.removeEventListener("storage", notify);
    window.removeEventListener("sentra-prefs", notify);
  };
}

function readStoredPref(key: string, fallback: string): string {
  try {
    return localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}

export function ResearchDesk({
  companies,
  company,
  date,
  scope,
  cutoffMode,
  report,
  error,
  backendConnected,
  backendError,
  sourceStatus,
  activeRun,
  vaultLatestVersion,
}: DeskProps) {
  const router = useRouter();
  const [inspecting, setInspecting] = useState(false);
  const readingMode = useSyncExternalStore(
    subscribePrefs,
    () => readStoredPref("sentra-reading-mode", "standard") as ReadingMode,
    () => "standard" as ReadingMode,
  );
  const language = useSyncExternalStore(
    subscribePrefs,
    () => readStoredPref("sentra-language", "en") as ExplanationLanguage,
    () => "en" as ExplanationLanguage,
  );
  const [active, setActive] = useState("finding");
  const compact = useSyncExternalStore(
    subscribeCompact,
    () => window.matchMedia(compactQuery).matches,
    () => false,
  );
  const triggerId = useRef("finding-citation");

  // Live SSE run creation state
  const [question, setQuestion] = useState(
    "How did revenue change, and did profitability improve?",
  );
  const [runScope, setRunScope] = useState<"Consolidated" | "Standalone">(
    scope,
  );
  const [runCutoffMode, setRunCutoffMode] = useState<"replay" | "public">(
    cutoffMode,
  );
  const [providerMode, setProviderMode] = useState<
    "auto" | "fixture_only" | "live_required"
  >("auto");
  const [running, setRunning] = useState(false);
  const [streamEvents, setStreamEvents] = useState<RunEventRecord[]>([]);
  const [streamNotice, setStreamNotice] = useState<string | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const [createdRunId, setCreatedRunId] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  const reportSections: ReportSectionLink[] = report
    ? [
        { id: "finding", name: "Revenue growth", icon: "finding" },
        ...(report.revenue.status === "supported"
          ? [
              {
                id: "annual-revenue",
                name: "Annual revenue",
                icon: "revenue" as const,
              },
            ]
          : []),
        { id: "questions", name: "Open question", icon: "questions" },
      ]
    : [];

  useEffect(() => {
    const syncHash = () => setActive(window.location.hash.slice(1) || "finding");
    syncHash();
    window.addEventListener("hashchange", syncHash);
    return () => {
      window.removeEventListener("hashchange", syncHash);
      abortRef.current?.abort();
    };
  }, []);

  function navigateSection(id: string) {
    if (window.location.hash !== "#" + id)
      window.history.pushState(null, "", "#" + id);
    document.getElementById(id)?.scrollIntoView();
    document.getElementById(id)?.focus();
    setActive(id);
  }

  function openInspector(id: string) {
    triggerId.current = id;
    if (inspecting) document.getElementById("inspector-heading")?.focus();
    setInspecting(true);
  }

  function closeInspector() {
    setInspecting(false);
    requestAnimationFrame(() => {
      const button = document.getElementById(triggerId.current);
      const target = button?.getClientRects().length
        ? button
        : document.getElementById("finding-citation");
      target?.focus();
    });
  }

  async function startCouncilRun(event: React.FormEvent) {
    event.preventDefault();
    if (running) return;
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    setRunning(true);
    setRunError(null);
    setStreamEvents([]);
    setStreamNotice("Submitting research run…");

    try {
      const initial = await clientApiFetch<ResearchRunDetailResponse>(
        "/api/research/runs",
        {
          company_id: company,
          question,
          as_of: date || null,
          cutoff_mode: runCutoffMode,
          reporting_scope: runScope,
          provider_mode: providerMode,
          async_execution: true,
        },
      );
      const runId = initial.run.run_id;
      setCreatedRunId(runId);
      setStreamEvents(initial.events);
      const lastSeq = initial.events.at(-1)?.sequence ?? 0;
      setStreamNotice(`Streaming persisted SSE events for ${runId}…`);

      const completion = await consumeRunEventsStream({
        runId,
        initialLastSequence: lastSeq,
        signal: controller.signal,
        onEvent: (ev) => {
          setStreamEvents((prev) =>
            prev.some((existing) => existing.sequence === ev.sequence)
              ? prev
              : [...prev, ev],
          );
        },
        onReconnect: (seq, attempt) => {
          setStreamNotice(
            `SSE stream interrupted — reconnecting with Last-Event-ID ${seq} (attempt ${attempt})…`,
          );
        },
        onComplete: (done) => {
          setStreamNotice(
            `Stream completed (${done.status}) at sequence #${done.last_sequence}. Fetching durable report…`,
          );
        },
      });

      const durable = await clientApiFetch<ResearchRunDetailResponse>(
        `/api/research/runs/${encodeURIComponent(runId)}`,
      );
      setStreamEvents(durable.events);

      if (completion.status === "published" && durable.report) {
        setStreamNotice(
          `Durable report ${durable.report.report_id} (${durable.report.version}) ready.`,
        );
        const params = new URLSearchParams({
          company,
          date,
          scope: runScope,
          cutoffMode: runCutoffMode,
          runId,
        });
        router.push(`/?${params.toString()}`);
        router.refresh();
      } else {
        setRunError(
          durable.run.error_message ||
            `Run ended with status "${durable.run.status}" (${durable.run.error_code || "no_report"}).`,
        );
      }
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setRunError(
        err instanceof Error ? err.message : "Failed to run Council research.",
      );
      setStreamNotice(null);
    } finally {
      setRunning(false);
    }
  }

  const unhealthyProviders =
    sourceStatus?.providers.filter((p) => p.status !== "healthy") ?? [];

  return (
    <WorkspaceShell
      currentRoute="/"
      routeLabel="Research Desk"
      modeLabel={report?.mode ?? "DEMO DATA"}
      backendLabel={backendConnected ? "Live API connected" : "Demo fixture mode"}
      skipTarget="#desk"
      skipLabel="Skip to Research Desk"
      reportSections={reportSections}
      activeSection={active}
      onNavigateSection={navigateSection}
    >
      <div className="vintage-bar" aria-label="Data vintage and provider status">
        {backendConnected && sourceStatus ? (
          <>
            <span className="vintage-pill">
              Atlas: {sourceStatus.documents_total} version(s) ·{" "}
              {sourceStatus.synthetic_documents_count} synthetic ·{" "}
              {sourceStatus.genuine_documents_count} genuine
            </span>
            {sourceStatus.unknown_publication_time_count > 0 && (
              <span className="vintage-pill warn">
                {sourceStatus.unknown_publication_time_count} unknown publication
                time
              </span>
            )}
            {unhealthyProviders.map((prov) => (
              <Link
                key={prov.provider_id}
                href="/evidence#sources"
                className={`vintage-pill ${
                  prov.status === "unavailable" ? "err" : "warn"
                }`}
              >
                <AlertTriangle size={12} />
                {prov.provider_id}: {prov.status}
                {prov.last_error_code ? ` (${prov.last_error_code})` : ""}
              </Link>
            ))}
          </>
        ) : (
          <span className="vintage-pill warn">
            {backendError
              ? backendError
              : "Phase 2 synthetic fixture (DEMO DATA)"}
          </span>
        )}
      </div>

      <div id="desk" tabIndex={-1}>
        <form action="/" method="get" className="selection">
          <div className="field">
            <label htmlFor="company">Company</label>
            <select id="company" name="company" defaultValue={company}>
              {companies.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                </option>
              ))}
            </select>
          </div>
          <div className="field">
            <label htmlFor="scope-filter">Scope</label>
            <select id="scope-filter" name="scope" defaultValue={scope}>
              <option value="Consolidated">Consolidated</option>
              <option value="Standalone">Standalone</option>
            </select>
          </div>
          <div className="field">
            <label htmlFor="as-of">As-of date</label>
            <input
              id="as-of"
              type="date"
              name="date"
              required
              defaultValue={date}
            />
          </div>
          <button className="apply" type="submit">
            Open report <ArrowRight size={15} />
          </button>
        </form>

        {backendConnected && (
          <details className="run-creator" open={!report || running || !!runError}>
            <summary>Create live Council report (SSE)</summary>
            <form onSubmit={startCouncilRun} className="control-bar">
              <div className="field grow">
                <label htmlFor="council-question">Research question</label>
                <input
                  id="council-question"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  required
                />
              </div>
              <div className="field">
                <label htmlFor="council-scope">Scope</label>
                <select
                  id="council-scope"
                  value={runScope}
                  onChange={(e) =>
                    setRunScope(
                      e.target.value as "Consolidated" | "Standalone",
                    )
                  }
                >
                  <option value="Consolidated">Consolidated</option>
                  <option value="Standalone">Standalone</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="council-cutoff-mode">Cutoff mode</label>
                <select
                  id="council-cutoff-mode"
                  value={runCutoffMode}
                  onChange={(e) =>
                    setRunCutoffMode(e.target.value as "replay" | "public")
                  }
                >
                  <option value="replay">replay</option>
                  <option value="public">public</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="council-provider-mode">Provider mode</label>
                <select
                  id="council-provider-mode"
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
              <button className="apply" type="submit" disabled={running}>
                <Play size={14} />
                {running ? "Running…" : "Start Council run"}
              </button>
            </form>
            {streamNotice && (
              <p className="muted" role="status" style={{ marginTop: 10 }}>
                {streamNotice}
                {createdRunId && (
                  <>
                    {" "}
                    <Link
                      href={`/council?run=${encodeURIComponent(createdRunId)}`}
                      className="text-action"
                      style={{ display: "inline-flex", marginTop: 0 }}
                    >
                      Inspect in Council
                    </Link>
                  </>
                )}
              </p>
            )}
            {runError && (
              <div className="alert-box error" role="alert">
                <strong className="rejected">Council run did not publish: </strong>
                {runError}
              </div>
            )}
            {streamEvents.length > 0 && (
              <ol
                className="stage-list"
                aria-label="Council progress events"
              >
                {streamEvents.map((ev) => (
                  <li key={ev.event_id} className="stage-item">
                    <span className="mono">#{ev.sequence}</span>
                    <span>
                      <strong>{ev.stage}</strong> · {ev.detail}
                    </span>
                    <span className="mono muted">{ev.status}</span>
                  </li>
                ))}
              </ol>
            )}
          </details>
        )}

        {report ? (
          <div className="reading-layout">
            <div>
              <Report
                report={report}
                date={date}
                readingMode={readingMode}
                onReadingModeChange={(mode) => {
                  try {
                    localStorage.setItem("sentra-reading-mode", mode);
                    window.dispatchEvent(new Event("sentra-prefs"));
                  } catch {}
                }}
                language={language}
                onLanguageChange={(lang) => {
                  try {
                    localStorage.setItem("sentra-language", lang);
                    window.dispatchEvent(new Event("sentra-prefs"));
                  } catch {}
                }}
                onInspect={() => openInspector("finding-citation")}
              />
              {backendConnected && activeRun && (
                <section
                  className="report"
                  style={{ paddingTop: 0 }}
                  aria-label="Council and Vault links"
                >
                  <div className="card">
                    <h3>Council synthesis & Vault lineage</h3>
                    {report.disagreementSummary && (
                      <p className="muted">{report.disagreementSummary}</p>
                    )}
                    <p className="mono muted" style={{ fontSize: 12 }}>
                      Run {activeRun.run_id} · Execution{" "}
                      {report.executionMode ?? "fixture_only"} · Vault{" "}
                      {vaultLatestVersion > 1
                        ? `v${vaultLatestVersion} available (v1 parent shown at cutoff)`
                        : report.version}
                    </p>
                    <div
                      style={{
                        display: "flex",
                        flexWrap: "wrap",
                        gap: 12,
                        marginTop: 12,
                      }}
                    >
                      <Link
                        href={`/council?run=${encodeURIComponent(activeRun.run_id)}`}
                        className="secondary-btn"
                      >
                        View synthesis &amp; arguments
                      </Link>
                      <Link
                        href={`/shocklab?report=${encodeURIComponent(report.id)}`}
                        className="secondary-btn"
                      >
                        Compare versions ({vaultLatestVersion > 1 ? `v${vaultLatestVersion}` : "v1"})
                      </Link>
                      <Link
                        href={`/vault?report=${encodeURIComponent(report.id)}`}
                        className="secondary-btn"
                      >
                        Open in Vault
                      </Link>
                      <Link
                        href={`/evidence?company=${encodeURIComponent(report.companyId)}`}
                        className="secondary-btn"
                      >
                        Inspect facts &amp; lineage
                      </Link>
                    </div>
                  </div>
                </section>
              )}
            </div>
            {inspecting ? (
              <Evidence
                modal={compact}
                report={report}
                onRetry={() => router.refresh()}
                onClose={closeInspector}
              />
            ) : (
              <SourceOverview
                report={report}
                onInspect={() => openInspector("source-citation")}
              />
            )}
          </div>
        ) : (
          <section className="empty-report">
            <h1>
              {error ? "Check report selection" : "No report at this cutoff"}
            </h1>
            <p className="muted">
              {error ||
                "This workspace had no eligible published report for the selected company by the end of this date in India."}
            </p>
            <div style={{ display: "flex", gap: 12, flexWrap: "wrap", marginTop: 16 }}>
              <Link className="text-action" href="/">
                {backendConnected ? "Reset filters & reopen desk" : "Open default demo report"}{" "}
                <ArrowRight size={15} />
              </Link>
              {backendConnected && (
                <button
                  type="button"
                  className="secondary-btn"
                  onClick={() => router.refresh()}
                >
                  <RefreshCw size={14} /> Refresh
                </button>
              )}
            </div>
          </section>
        )}
      </div>
    </WorkspaceShell>
  );
}
