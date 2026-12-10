import Link from "next/link";
import { WorkspaceShell } from "@/components/workspace-shell";
import { timestampLabel } from "@/lib/research";
import {
  backendOfflineMessage,
  serverApiFetch,
  type CompanyDetailResponse,
  type EvidenceQueryResponse,
  type ResearchRunDetailResponse,
  type ResearchRunSummary,
} from "@/lib/sentra-api";

export const dynamic = "force-dynamic";

export default async function CompanyWorkspacePage({
  params,
  searchParams,
}: {
  params: Promise<{ companyId: string }>;
  searchParams: Promise<{ scope?: string; asOf?: string }>;
}) {
  const { companyId } = await params;
  const { scope, asOf } = await searchParams;
  const selectedScope =
    scope === "Standalone" || scope === "Consolidated" ? scope : "";
  const selectedAsOf = asOf ?? "";

  let backendConnected = false;
  let backendError: string | null = null;
  let detail: CompanyDetailResponse | null = null;
  let evidence: EvidenceQueryResponse | null = null;
  let runs: ResearchRunSummary[] = [];
  let latestDetail: ResearchRunDetailResponse | null = null;

  try {
    const evParams = new URLSearchParams({ company_id: companyId });
    if (selectedScope) evParams.set("reporting_scope", selectedScope);
    if (selectedAsOf) evParams.set("as_of", selectedAsOf);

    const [compRes, evRes, runsRes] = await Promise.all([
      serverApiFetch<CompanyDetailResponse>(
        `/api/companies/${encodeURIComponent(companyId)}`,
      ),
      serverApiFetch<EvidenceQueryResponse>(`/api/evidence?${evParams.toString()}`),
      serverApiFetch<{ runs: ResearchRunSummary[] }>(
        `/api/research/runs?company_id=${encodeURIComponent(companyId)}`,
      ),
    ]);
    backendConnected = true;
    detail = compRes;
    evidence = evRes;
    runs = runsRes.runs;

    const latestPublished = runs.find((r) => r.status === "published");
    if (latestPublished) {
      latestDetail = await serverApiFetch<ResearchRunDetailResponse>(
        `/api/research/runs/${encodeURIComponent(latestPublished.run_id)}`,
      ).catch(() => null);
    }
  } catch (err) {
    backendConnected = false;
    backendError = backendOfflineMessage(err);
  }

  const modeLabel = detail?.documents.some((d) => !d.is_synthetic)
    ? detail.documents.some((d) => d.is_synthetic)
      ? "MIXED"
      : "GENUINE FILING"
    : "DEMO DATA";

  return (
    <WorkspaceShell
      currentRoute="/companies"
      routeLabel={detail?.display_name ?? companyId}
      modeLabel={modeLabel}
      backendLabel={backendConnected ? "Live API connected" : "Backend offline"}
      skipLabel="Skip to Company Workspace"
    >
      <div id="main-content" tabIndex={-1} className="page-body">
        <Link className="text-action" href="/companies" style={{ marginTop: 0 }}>
          ← All companies
        </Link>
        <header className="page-header" style={{ marginTop: 10 }}>
          <div>
            <p className="kicker">
              {companyId} · {detail?.ticker || "Unlisted"} / {detail?.exchange || "—"}
            </p>
            <h1>{detail?.display_name ?? companyId}</h1>
            <p className="muted">
              {detail?.legal_name || "Issuer identity, available filings, dated metrics, and open research questions."}
            </p>
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
            <Link
              href={`/?company=${encodeURIComponent(companyId)}`}
              className="apply"
            >
              Open Research Desk
            </Link>
            <Link
              href={`/evidence?company=${encodeURIComponent(companyId)}`}
              className="secondary-btn"
            >
              Evidence &amp; Graph
            </Link>
          </div>
        </header>

        {!backendConnected || !detail ? (
          <div className="alert-box error" role="alert">
            <strong className="rejected">Company data unavailable: </strong>
            {backendError || `Company ${companyId} could not be loaded.`}
          </div>
        ) : (
          <>
            <form
              method="get"
              action={`/companies/${encodeURIComponent(companyId)}`}
              className="control-bar"
            >
              <div className="field">
                <label htmlFor="cw-scope">Reporting scope</label>
                <select id="cw-scope" name="scope" defaultValue={selectedScope}>
                  <option value="">All scopes</option>
                  <option value="Consolidated">Consolidated</option>
                  <option value="Standalone">Standalone</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="cw-date">As-of cutoff</label>
                <input
                  id="cw-date"
                  type="date"
                  name="asOf"
                  defaultValue={selectedAsOf}
                />
              </div>
              <button type="submit" className="apply">
                Apply filter
              </button>
            </form>

            <section className="card" style={{ marginTop: 22 }} aria-label="Available filings">
              <h2>Available filings ({detail.documents.length})</h2>
              <div
                className="data-table-wrap"
                tabIndex={0}
                role="region"
                aria-label="Company filings table"
              >
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Title</th>
                      <th>Version</th>
                      <th>Scope</th>
                      <th>Period</th>
                      <th>Published</th>
                      <th>Observed</th>
                      <th>Trust / Rights</th>
                    </tr>
                  </thead>
                  <tbody>
                    {detail.documents.map((doc) => (
                      <tr key={doc.document_version_id}>
                        <td>
                          <strong>{doc.title}</strong>
                          <br />
                          <span className="mono muted">{doc.document_version_id}</span>
                        </td>
                        <td className="mono">{doc.version_label}</td>
                        <td>{doc.reporting_scope}</td>
                        <td>{doc.period_label}</td>
                        <td>
                          {doc.published_at
                            ? timestampLabel(doc.published_at)
                            : "Unknown"}
                        </td>
                        <td>{timestampLabel(doc.observed_at)}</td>
                        <td className="mono">
                          {doc.source_trust_tier} ·{" "}
                          {doc.is_synthetic ? "DEMO DATA" : "GENUINE"} · model:{" "}
                          {doc.permissions.model_processing}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            <section className="card" style={{ marginTop: 22 }} aria-label="Dated metrics">
              <h2>Dated metrics ({evidence?.items.length ?? 0})</h2>
              {evidence && evidence.items.length > 0 ? (
                <div
                  className="data-table-wrap"
                  tabIndex={0}
                  role="region"
                  aria-label="Company dated metrics table"
                >
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Metric</th>
                        <th>Scope</th>
                        <th>Period</th>
                        <th className="num">Value</th>
                        <th>Unit</th>
                        <th>Locator</th>
                        <th>Review status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {evidence.items.map(({ fact, document }) => (
                        <tr key={fact.fact_id}>
                          <td>{fact.metric_label}</td>
                          <td>{fact.reporting_scope}</td>
                          <td>{fact.period_label}</td>
                          <td className="num">{fact.value_decimal}</td>
                          <td>{fact.display_unit}</td>
                          <td className="mono">
                            p.{fact.locator.page} t.{fact.locator.table}
                          </td>
                          <td>
                            {fact.is_hand_checked
                              ? "Source cell checked"
                              : document.is_synthetic
                                ? "Demo candidate"
                                : "Unreviewed candidate"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="muted">No dated metrics matched the selected scope and cutoff.</p>
              )}
            </section>

            <div className="panel-grid">
              <section className="card" aria-label="Open questions">
                <h2>Open research questions</h2>
                {latestDetail?.report?.open_questions.length ? (
                  <ul className="stage-list">
                    {latestDetail.report.open_questions.map((oq) => (
                      <li key={oq.question_id} className="stage-item">
                        <span className="review mono">{oq.status}</span>
                        <span>
                          <strong>{oq.question}</strong>
                          <br />
                          <span className="muted">{oq.reason}</span>
                        </span>
                        <span className="mono muted">{oq.question_id}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="muted">No open questions recorded in the latest published run.</p>
                )}
              </section>

              <section className="card" aria-label="Issuer runs">
                <h2>Council runs ({runs.length})</h2>
                {runs.length > 0 ? (
                  <ul className="stage-list">
                    {runs.slice(0, 5).map((r) => (
                      <li key={r.run_id} className="stage-item">
                        <span className="mono">{r.status}</span>
                        <span>
                          {r.as_of || "Latest"} · {r.question}
                        </span>
                        <Link
                          href={`/council?run=${encodeURIComponent(r.run_id)}`}
                          className="secondary-btn"
                        >
                          Inspect
                        </Link>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="muted">No research runs recorded for this issuer.</p>
                )}
              </section>
            </div>
          </>
        )}
      </div>
    </WorkspaceShell>
  );
}
