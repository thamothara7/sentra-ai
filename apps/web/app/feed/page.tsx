import Link from "next/link";
import { WorkspaceShell } from "@/components/workspace-shell";
import { timestampLabel } from "@/lib/research";
import {
  backendOfflineMessage,
  serverApiFetch,
  type CompanySummary,
  type FeedResponse,
} from "@/lib/sentra-api";

export const dynamic = "force-dynamic";

export default async function IntelligenceFeedPage({
  searchParams,
}: {
  searchParams: Promise<{
    company?: string;
    kind?: string;
    quarantinedOnly?: string;
  }>;
}) {
  const { company, kind, quarantinedOnly } = await searchParams;
  const selectedCompany = company ?? "";
  const selectedKind = kind ?? "";
  const onlyQuarantined = quarantinedOnly === "true";

  let backendConnected = false;
  let backendError: string | null = null;
  let companies: CompanySummary[] = [];
  let feed: FeedResponse | null = null;

  try {
    const params = new URLSearchParams();
    if (selectedCompany) params.set("company_id", selectedCompany);
    if (selectedKind) params.set("kind", selectedKind);
    if (onlyQuarantined) params.set("quarantined_only", "true");

    const [compRes, feedRes] = await Promise.all([
      serverApiFetch<{ companies: CompanySummary[] }>("/api/companies"),
      serverApiFetch<FeedResponse>(
        `/api/feed${params.toString() ? "?" + params.toString() : ""}`,
      ),
    ]);
    backendConnected = true;
    companies = compRes.companies;
    feed = feedRes;
  } catch (err) {
    backendConnected = false;
    backendError = backendOfflineMessage(err);
  }

  return (
    <WorkspaceShell
      currentRoute="/feed"
      routeLabel="Intelligence Feed"
      modeLabel="DEMO DATA"
      backendLabel={backendConnected ? "Live API connected" : "Backend offline"}
      skipLabel="Skip to Intelligence Feed"
    >
      <div id="main-content" tabIndex={-1} className="page-body">
        <header className="page-header">
          <div>
            <p className="kicker">Chronological events & quarantine view</p>
            <h1>Intelligence Feed</h1>
            <p className="muted">
              Inspect every recorded import, Shield screening decision, ShockLab submission, Council run, and candidate fact audit in reverse chronological order.
            </p>
          </div>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <Link
              href="/feed"
              className={!onlyQuarantined ? "apply" : "secondary-btn"}
            >
              All events
            </Link>
            <Link
              href="/feed?quarantinedOnly=true"
              className={onlyQuarantined ? "apply" : "secondary-btn"}
            >
              Quarantine view
            </Link>
          </div>
        </header>

        {!backendConnected || !feed ? (
          <div className="alert-box error" role="alert">
            <strong className="rejected">Research API unavailable: </strong>
            {backendError}
          </div>
        ) : (
          <>
            <form method="get" action="/feed" className="control-bar">
              <div className="field">
                <label htmlFor="feed-company">Company</label>
                <select
                  id="feed-company"
                  name="company"
                  defaultValue={selectedCompany}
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
                <label htmlFor="feed-kind">Event type</label>
                <select id="feed-kind" name="kind" defaultValue={selectedKind}>
                  <option value="">All event kinds</option>
                  <option value="import">Atlas imports</option>
                  <option value="shield">Shield screening</option>
                  <option value="shock">ShockLab events</option>
                  <option value="run">Council runs</option>
                  <option value="fact_review">Fact audits</option>
                </select>
              </div>
              <div className="field">
                <label htmlFor="feed-quarantine">Disposition</label>
                <select
                  id="feed-quarantine"
                  name="quarantinedOnly"
                  defaultValue={onlyQuarantined ? "true" : "false"}
                >
                  <option value="false">All dispositions</option>
                  <option value="true">Quarantined &amp; rejected only</option>
                </select>
              </div>
              <button type="submit" className="apply">
                Filter feed
              </button>
            </form>

            <section className="card" style={{ marginTop: 22 }} aria-label="Feed timeline">
              <h2>
                Events ({feed.total}) · Quarantined/rejected ({feed.quarantined_count})
              </h2>
              {feed.items.length > 0 ? (
                <div
                  className="data-table-wrap"
                  tabIndex={0}
                  role="region"
                  aria-label="Intelligence feed table"
                >
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>Recorded (IST)</th>
                        <th>Kind</th>
                        <th>Company</th>
                        <th>Disposition</th>
                        <th>Reason / Summary</th>
                        <th>Sentiment</th>
                        <th>Inspect</th>
                      </tr>
                    </thead>
                    <tbody>
                      {feed.items.map((item) => (
                        <tr key={item.item_id}>
                          <td className="mono">
                            {timestampLabel(item.occurred_at)}
                          </td>
                          <td className="mono">{item.kind}</td>
                          <td className="mono">{item.company_id || "—"}</td>
                          <td>
                            <span
                              className={
                                [
                                  "eligible",
                                  "published",
                                  "revised",
                                  "imported",
                                  "confirmed_checked",
                                ].includes(item.disposition)
                                  ? "supported"
                                  : [
                                        "quarantined",
                                        "paused",
                                        "scenario",
                                        "insufficient_evidence",
                                      ].includes(item.disposition)
                                    ? "review"
                                    : "rejected"
                              }
                            >
                              {item.disposition}
                            </span>
                          </td>
                          <td>
                            <strong>{item.title}</strong>
                            <br />
                            <span className="muted">{item.reason}</span>
                          </td>
                          <td>{item.sentiment_polarity || "—"}</td>
                          <td>
                            {item.report_id ? (
                              <Link
                                href={`/shocklab?report=${encodeURIComponent(item.report_id)}`}
                                className="secondary-btn"
                              >
                                ShockLab
                              </Link>
                            ) : item.run_id ? (
                              <Link
                                href={`/council?run=${encodeURIComponent(item.run_id)}`}
                                className="secondary-btn"
                              >
                                Council
                              </Link>
                            ) : (
                              <Link
                                href={`/evidence${item.company_id ? `?company=${encodeURIComponent(item.company_id)}` : ""}`}
                                className="secondary-btn"
                              >
                                Evidence
                              </Link>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p className="muted">No events matched the selected filters.</p>
              )}
            </section>
          </>
        )}
      </div>
    </WorkspaceShell>
  );
}
