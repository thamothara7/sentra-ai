import Link from "next/link";
import { WorkspaceShell } from "@/components/workspace-shell";
import { timestampLabel } from "@/lib/research";
import { backendOfflineMessage, serverApiFetch } from "@/lib/sentra-api-server";
import {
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
    fromDate?: string;
    toDate?: string;
    event?: string;
  }>;
}) {
  const { company, kind, quarantinedOnly, fromDate, toDate, event } =
    await searchParams;
  const selectedCompany = company ?? "";
  const selectedKind = kind ?? "";
  const onlyQuarantined = quarantinedOnly === "true";
  const selectedFrom = fromDate ?? "";
  const selectedTo = toDate ?? "";
  const selectedEventId = event ?? "";

  let backendConnected = false;
  let backendError: string | null = null;
  let queryError: string | null = null;
  let companies: CompanySummary[] = [];
  let feed: FeedResponse | null = null;

  try {
    const compRes = await serverApiFetch<{ companies: CompanySummary[] }>(
      "/api/companies",
    );
    backendConnected = true;
    companies = compRes.companies;

    const params = new URLSearchParams();
    if (selectedCompany) params.set("company_id", selectedCompany);
    if (selectedKind) params.set("kind", selectedKind);
    if (onlyQuarantined) params.set("quarantined_only", "true");
    if (selectedFrom) params.set("from_date", selectedFrom);
    if (selectedTo) params.set("to_date", selectedTo);

    feed = await serverApiFetch<FeedResponse>(
      `/api/feed${params.toString() ? "?" + params.toString() : ""}`,
    );
  } catch (err) {
    if (backendConnected) {
      queryError =
        err instanceof Error ? err.message : "Failed to filter intelligence feed.";
    } else {
      backendError = backendOfflineMessage(err);
    }
  }

  const hasGenuine =
    feed?.items.some((i) => i.data_mode === "GENUINE FILING") ?? false;
  const hasSynthetic =
    feed?.items.some((i) => i.data_mode === "DEMO DATA") ?? false;
  const modeLabel = hasGenuine
    ? hasSynthetic
      ? "MIXED"
      : "GENUINE FILING"
    : "DEMO DATA";

  const inspectItem = selectedEventId
    ? feed?.items.find((item) => item.item_id === selectedEventId) ?? null
    : null;

  const baseFilterQuery = new URLSearchParams();
  if (selectedCompany) baseFilterQuery.set("company", selectedCompany);
  if (selectedKind) baseFilterQuery.set("kind", selectedKind);
  if (onlyQuarantined) baseFilterQuery.set("quarantinedOnly", "true");
  if (selectedFrom) baseFilterQuery.set("fromDate", selectedFrom);
  if (selectedTo) baseFilterQuery.set("toDate", selectedTo);
  const returnFeedHref = `/feed${baseFilterQuery.toString() ? "?" + baseFilterQuery.toString() : ""}`;

  return (
    <WorkspaceShell
      currentRoute="/feed"
      routeLabel={onlyQuarantined ? "Quarantine Queue" : "Intelligence Feed"}
      modeLabel={modeLabel}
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

        {!backendConnected ? (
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
                <select
                  id="feed-kind"
                  name="kind"
                  defaultValue={selectedKind}
                >
                  <option value="">All kinds</option>
                  <option value="import">import</option>
                  <option value="shield">shield</option>
                  <option value="shock">shock</option>
                  <option value="run">run</option>
                  <option value="fact_review">fact_review</option>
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
              <div className="field">
                <label htmlFor="feed-from">From date</label>
                <input
                  id="feed-from"
                  type="date"
                  name="fromDate"
                  defaultValue={selectedFrom}
                />
              </div>
              <div className="field">
                <label htmlFor="feed-to">To date</label>
                <input
                  id="feed-to"
                  type="date"
                  name="toDate"
                  defaultValue={selectedTo}
                />
              </div>
              <button type="submit" className="apply">
                Filter feed
              </button>
            </form>

            {queryError && (
              <div className="alert-box error" role="alert">
                {queryError}
              </div>
            )}

            {inspectItem && (
              <section
                className="card"
                style={{ marginTop: 18, borderColor: "var(--review)" }}
                aria-label="Selected quarantine or event review record"
              >
                <p className="kicker">
                  Review record · {inspectItem.kind} · {inspectItem.disposition}
                  {inspectItem.decision_id ? ` · ${inspectItem.decision_id}` : ""}
                </p>
                <h2>{inspectItem.title}</h2>
                <p>
                  <strong>Decision reason: </strong>
                  {inspectItem.reason}
                </p>
                {inspectItem.needed_corroboration && (
                  <p className="review" style={{ marginTop: 6 }}>
                    <strong>Missing or needed corroboration: </strong>
                    {inspectItem.needed_corroboration}
                  </p>
                )}
                {inspectItem.excerpt_preview && (
                  <blockquote
                    className="muted"
                    style={{
                      margin: "10px 0 0",
                      paddingLeft: 12,
                      borderLeft: "2px solid var(--outline)",
                    }}
                  >
                    Excerpt: {inspectItem.excerpt_preview}
                  </blockquote>
                )}
                <dl className="meta" style={{ marginTop: 12 }}>
                  <div>
                    <dt>Decision time</dt>
                    <dd>{timestampLabel(inspectItem.occurred_at)}</dd>
                  </div>
                  <div>
                    <dt>Provider / Origin</dt>
                    <dd>
                      {inspectItem.provider || "Atlas store"}{" "}
                      {inspectItem.data_mode ? `· ${inspectItem.data_mode}` : ""}
                    </dd>
                  </div>
                  <div>
                    <dt>Review status / Research impact</dt>
                    <dd>
                      {inspectItem.review_outcome || inspectItem.disposition}
                      {inspectItem.report_id
                        ? ` · Report ${inspectItem.report_id}`
                        : " · Excluded from factual bundles until corroborated/checked"}
                    </dd>
                  </div>
                </dl>
                <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 12 }}>
                  <Link href={returnFeedHref} className="apply">
                    Return to filtered feed
                  </Link>
                  <Link
                    href={`/evidence${inspectItem.company_id ? `?company=${encodeURIComponent(inspectItem.company_id)}` : ""}#quarantine`}
                    className="secondary-btn"
                  >
                    Open Shield audit in Evidence
                  </Link>
                </div>
              </section>
            )}

            {feed && (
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
                      <caption className="sr-only">
                        Chronological intelligence feed events and quarantine dispositions
                      </caption>
                      <thead>
                        <tr>
                          <th scope="col">Recorded (IST)</th>
                          <th scope="col">Kind / Source</th>
                          <th scope="col">Company</th>
                          <th scope="col">Disposition</th>
                          <th scope="col">Reason / Summary</th>
                          <th scope="col">Sentiment</th>
                          <th scope="col">Inspect</th>
                        </tr>
                      </thead>
                      <tbody>
                        {feed.items.map((item) => {
                          const itemParams = new URLSearchParams(baseFilterQuery);
                          itemParams.set("event", item.item_id);
                          return (
                            <tr key={item.item_id}>
                              <td className="mono">
                                {timestampLabel(item.occurred_at)}
                              </td>
                              <td className="mono">
                                {item.kind}
                                {item.data_mode && (
                                  <>
                                    <br />
                                    <span className="muted">{item.data_mode}</span>
                                  </>
                                )}
                              </td>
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
                                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                                  <Link
                                    href={`/feed?${itemParams.toString()}`}
                                    className="secondary-btn"
                                  >
                                    Review
                                  </Link>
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
                                      href={`/evidence${item.company_id ? `?company=${encodeURIComponent(item.company_id)}` : ""}#quarantine`}
                                      className="secondary-btn"
                                    >
                                      Evidence
                                    </Link>
                                  )}
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <p className="muted">
                    {onlyQuarantined
                      ? "The selected date range or issuer filter has no held or quarantined items."
                      : "No events matched the selected filters."}
                  </p>
                )}
              </section>
            )}
          </>
        )}
      </div>
    </WorkspaceShell>
  );
}
