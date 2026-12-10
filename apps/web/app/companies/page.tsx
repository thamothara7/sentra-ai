import Link from "next/link";
import { WorkspaceShell } from "@/components/workspace-shell";
import { backendOfflineMessage, serverApiFetch } from "@/lib/sentra-api-server";
import type { CompanySummary } from "@/lib/sentra-api";

export const dynamic = "force-dynamic";

export default async function CompaniesIndexPage() {
  let companies: CompanySummary[] = [];
  let backendConnected = false;
  let backendError: string | null = null;

  try {
    const res = await serverApiFetch<{ companies: CompanySummary[] }>(
      "/api/companies",
    );
    backendConnected = true;
    companies = res.companies;
  } catch (err) {
    backendConnected = false;
    backendError = backendOfflineMessage(err);
  }

  return (
    <WorkspaceShell
      currentRoute="/companies"
      routeLabel="Companies"
      modeLabel={
        companies.some((c) => c.has_genuine_data)
          ? companies.some((c) => c.has_synthetic_data)
            ? "MIXED"
            : "GENUINE FILING"
          : "DEMO DATA"
      }
      backendLabel={backendConnected ? "Live API connected" : "Backend offline"}
      skipLabel="Skip to Companies"
    >
      <div id="main-content" tabIndex={-1} className="page-body">
        <header className="page-header">
          <div>
            <p className="kicker">Issuer registry & reporting scopes</p>
            <h1>Company Workspaces</h1>
            <p className="muted">
              Select an issuer to inspect its imported filing versions, reporting scopes, dated metrics, and open research questions.
            </p>
          </div>
        </header>

        {!backendConnected ? (
          <div className="alert-box error" role="alert">
            <strong className="rejected">Research API unavailable: </strong>
            {backendError}
          </div>
        ) : companies.length === 0 ? (
          <div className="alert-box warn" role="status">
            No companies have been imported into Atlas yet.
          </div>
        ) : (
          <div className="panel-grid">
            {companies.map((c) => (
              <article key={c.company_id} className="card">
                <p className="kicker">
                  {c.company_id} ·{" "}
                  {c.has_genuine_data && c.has_synthetic_data
                    ? "MIXED"
                    : c.has_genuine_data
                      ? "GENUINE FILING"
                      : "DEMO DATA"}
                </p>
                <h2>{c.display_name}</h2>
                <p className="muted">{c.legal_name}</p>
                <dl className="meta" style={{ marginTop: 10 }}>
                  <div>
                    <dt>Ticker / Exchange</dt>
                    <dd>
                      {c.ticker || "—"} / {c.exchange || "—"}
                    </dd>
                  </div>
                  <div>
                    <dt>Document versions</dt>
                    <dd>{c.document_versions_count}</dd>
                  </div>
                  <div>
                    <dt>Extracted facts</dt>
                    <dd>{c.facts_count}</dd>
                  </div>
                  <div>
                    <dt>Scopes</dt>
                    <dd>{c.scopes.join(", ") || "—"}</dd>
                  </div>
                </dl>
                <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 14 }}>
                  <Link
                    href={`/companies/${encodeURIComponent(c.company_id)}`}
                    className="apply"
                  >
                    Open workspace
                  </Link>
                  <Link
                    href={`/?company=${encodeURIComponent(c.company_id)}`}
                    className="secondary-btn"
                  >
                    Research Desk
                  </Link>
                </div>
              </article>
            ))}
          </div>
        )}
      </div>
    </WorkspaceShell>
  );
}
