import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { WorkspaceShell } from "@/components/workspace-shell";
import { backendOfflineMessage, serverApiFetch } from "@/lib/sentra-api-server";
import {
  type CompanySummary,
  type FactReviewRecord,
  type ResearchRunSummary,
  type ShieldMetricsResponse,
  type SourceStatusResponse,
} from "@/lib/sentra-api";

export const dynamic = "force-dynamic";

export default async function OverviewPage() {
  let backendConnected = false;
  let backendError: string | null = null;
  let runs: ResearchRunSummary[] = [];
  let companies: CompanySummary[] = [];
  let shield: ShieldMetricsResponse | null = null;
  let sources: SourceStatusResponse | null = null;
  let reviews: FactReviewRecord[] = [];

  try {
    const [runsRes, compRes, shieldRes, srcRes, revRes] = await Promise.all([
      serverApiFetch<{ runs: ResearchRunSummary[] }>("/api/research/runs"),
      serverApiFetch<{ companies: CompanySummary[] }>("/api/companies"),
      serverApiFetch<ShieldMetricsResponse>("/api/shield/metrics"),
      serverApiFetch<SourceStatusResponse>("/api/sources/status"),
      serverApiFetch<FactReviewRecord[]>("/api/evidence/reviews"),
    ]);
    backendConnected = true;
    runs = runsRes.runs;
    companies = compRes.companies;
    shield = shieldRes;
    sources = srcRes;
    reviews = revRes;
  } catch (err) {
    backendConnected = false;
    backendError = backendOfflineMessage(err);
  }

  const pendingQuarantines =
    shield?.decisions.filter(
      (d) => d.decision !== "eligible" && d.review_outcome === "pending_review",
    ) ?? [];

  const overviewMode = sources?.genuine_documents_count
    ? sources.synthetic_documents_count
      ? "MIXED"
      : "GENUINE FILING"
    : "DEMO DATA";

  return (
    <WorkspaceShell
      currentRoute="/overview"
      routeLabel="Overview"
      modeLabel={overviewMode}
      backendLabel={backendConnected ? "Live API connected" : "Backend offline"}
      skipLabel="Skip to Workspace Overview"
    >
      <div id="main-content" tabIndex={-1} className="page-body">
        <header className="page-header">
          <div>
            <p className="kicker">Resume work & workspace health</p>
            <h1>Workspace Overview</h1>
            <p className="muted">
              Open recent research runs, inspect pending Shield quarantines or fact audits, and verify source availability.
            </p>
          </div>
          <Link href="/" className="apply">
            Start research <ArrowRight size={15} />
          </Link>
        </header>

        {!backendConnected ? (
          <div className="alert-box error" role="alert">
            <strong className="rejected">Research API unavailable: </strong>
            {backendError}{" "}
            <Link href="/overview" className="text-action" style={{ display: "inline-flex", marginTop: 0, marginRight: 12 }}>
              Retry refresh
            </Link>
            <Link href="/" className="text-action" style={{ display: "inline-flex", marginTop: 0 }}>
              Open Phase 2 demo desk →
            </Link>
          </div>
        ) : (
          <>
            <div className="panel-grid">
              <section className="card" aria-label="Recent research runs">
                <p className="kicker">Recent runs ({runs.length})</p>
                <h2>Resume research</h2>
                {runs.length > 0 ? (
                  <ul className="stage-list">
                    {runs.slice(0, 5).map((run) => (
                      <li key={run.run_id} className="stage-item">
                        <span
                          className={
                            run.status === "published"
                              ? "supported mono"
                              : run.status === "failed"
                                ? "rejected mono"
                                : "review mono"
                          }
                        >
                          {run.status}
                        </span>
                        <span>
                          <strong>{run.company_id}</strong> · {run.as_of || "Latest"}
                          <br />
                          <span className="muted">{run.question}</span>
                        </span>
                        <Link
                          href={
                            run.report_id
                              ? `/?company=${encodeURIComponent(run.company_id)}${run.as_of ? `&date=${encodeURIComponent(run.as_of)}` : ""}&runId=${encodeURIComponent(run.run_id)}`
                              : `/council?run=${encodeURIComponent(run.run_id)}`
                          }
                          className="secondary-btn"
                        >
                          Open
                        </Link>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="muted">
                    No runs recorded yet.{" "}
                    <Link href="/" className="text-action">
                      Start research
                    </Link>
                  </p>
                )}
              </section>

              <section className="card" aria-label="Pending reviews and source availability">
                <p className="kicker">Governance & availability</p>
                <h2>Pending reviews & sources</h2>
                <dl className="meta">
                  <div>
                    <dt>Issuers in Atlas</dt>
                    <dd>{companies.length}</dd>
                  </div>
                  <div>
                    <dt>Quarantined / rejected docs</dt>
                    <dd>
                      {(shield?.quarantined_count ?? 0) + (shield?.rejected_count ?? 0)}{" "}
                      ({pendingQuarantines.length} pending review)
                    </dd>
                  </div>
                  <div>
                    <dt>Audited candidate cells</dt>
                    <dd>{reviews.length}</dd>
                  </div>
                  <div>
                    <dt>Source corpus</dt>
                    <dd>
                      {sources?.documents_total ?? 0} docs ({sources?.synthetic_documents_count ?? 0}{" "}
                      synthetic, {sources?.genuine_documents_count ?? 0} genuine)
                    </dd>
                  </div>
                </dl>
                <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 14 }}>
                  <Link href="/evidence#quarantine" className="secondary-btn">
                    Review quarantine &amp; facts
                  </Link>
                  <Link href="/evidence#sources" className="secondary-btn">
                    Provider status
                  </Link>
                </div>
              </section>
            </div>
          </>
        )}
      </div>
    </WorkspaceShell>
  );
}
