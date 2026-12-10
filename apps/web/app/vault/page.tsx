import Link from "next/link";
import { WorkspaceShell } from "@/components/workspace-shell";
import { dateLabel, timestampLabel } from "@/lib/research";
import { backendOfflineMessage, serverApiFetch } from "@/lib/sentra-api-server";
import {
  type VaultCompareResponseRecord,
  type VaultReportSummaryRecord,
} from "@/lib/sentra-api";

export const dynamic = "force-dynamic";

export default async function ResearchVaultPage({
  searchParams,
}: {
  searchParams: Promise<{
    report?: string;
    from?: string;
    to?: string;
  }>;
}) {
  const { report: reportParam, from: fromParam, to: toParam } = await searchParams;

  let backendConnected = false;
  let backendError: string | null = null;
  let queryError: string | null = null;
  let reports: VaultReportSummaryRecord[] = [];
  let comparison: VaultCompareResponseRecord | null = null;

  const fromVersion = Math.max(1, Number(fromParam || 1) || 1);
  let toVersion = Math.max(1, Number(toParam || 2) || 2);

  try {
    reports = await serverApiFetch<VaultReportSummaryRecord[]>(
      "/api/vault/reports",
    );
    backendConnected = true;
    const selectedId = reportParam || reports[0]?.report_id || "";
    const chosenSummary = reports.find((r) => r.report_id === selectedId);
    if (!toParam && chosenSummary && chosenSummary.latest_version >= 2) {
      toVersion = chosenSummary.latest_version;
    }
    if (selectedId) {
      comparison = await serverApiFetch<VaultCompareResponseRecord>(
        `/api/vault/reports/${encodeURIComponent(selectedId)}/compare?from_version=${fromVersion}&to_version=${toVersion}`,
      );
    }
  } catch (err) {
    if (backendConnected) {
      queryError =
        err instanceof Error ? err.message : "Could not load Vault comparison.";
    } else {
      backendError = backendOfflineMessage(err);
    }
  }

  const modeLabel =
    comparison?.data_mode ?? reports[0]?.data_mode ?? "DEMO DATA";
  const selectedId = comparison?.report_id || reportParam || reports[0]?.report_id || "";
  const availableSnaps = comparison?.available_versions ?? [];
  const accessibleFallback =
    comparison?.left_snapshot || comparison?.right_snapshot || availableSnaps[0] || null;

  return (
    <WorkspaceShell
      currentRoute="/vault"
      routeLabel="Research Vault"
      modeLabel={modeLabel}
      backendLabel={backendConnected ? "Live API connected" : "Backend offline"}
      skipLabel="Skip to Research Vault"
    >
      <div id="main-content" tabIndex={-1} className="page-body">
        <header className="page-header">
          <div>
            <p className="kicker">Immutable report snapshots & version diffs</p>
            <h1>Research Vault</h1>
            <p className="muted">
              Compare any two persisted report versions side by side, inspect the initiating correction event, and trace changed claim receipts and underlying filing cells.
            </p>
          </div>
          {selectedId && (
            <Link
              href={`/shocklab?report=${encodeURIComponent(selectedId)}`}
              className="secondary-btn"
            >
              Submit event in ShockLab
            </Link>
          )}
        </header>

        {!backendConnected ? (
          <div className="alert-box error" role="alert">
            <strong className="rejected">Research API unavailable: </strong>
            {backendError || "Start the FastAPI backend to browse Vault snapshots."}
          </div>
        ) : reports.length === 0 ? (
          <div className="alert-box warn" role="status">
            No published reports exist in Research Vault yet. Create a report on Research Desk or AI Council first.{" "}
            <Link href="/" className="text-action" style={{ display: "inline-flex", marginTop: 0 }}>
              Open Research Desk →
            </Link>
          </div>
        ) : (
          <>
            <form method="get" action="/vault" className="control-bar">
              <div className="field grow">
                <label htmlFor="v-report">Published report</label>
                <select id="v-report" name="report" defaultValue={selectedId}>
                  {reports.map((r) => (
                    <option key={r.report_id} value={r.report_id}>
                      {r.company_id} · {r.latest_version} version(s) · {r.as_of || "latest"} · {r.report_id}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="v-from">Base version</label>
                <select id="v-from" name="from" defaultValue={String(fromVersion)}>
                  {(availableSnaps.length
                    ? availableSnaps.map((s) => s.version)
                    : [1, 2]
                  ).map((ver) => (
                    <option key={`from-${ver}`} value={String(ver)}>
                      v{ver}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="v-to">Compare version</label>
                <select id="v-to" name="to" defaultValue={String(toVersion)}>
                  {(availableSnaps.length >= 2
                    ? availableSnaps.map((s) => s.version)
                    : [1, 2]
                  ).map((ver) => (
                    <option key={`to-${ver}`} value={String(ver)}>
                      v{ver}
                    </option>
                  ))}
                </select>
              </div>
              <button type="submit" className="apply">
                Compare versions
              </button>
            </form>

            {queryError && (
              <div className="alert-box error" role="alert">
                {queryError}
              </div>
            )}

            {comparison?.unavailable_reason && (
              <div className="alert-box warn" role="status">
                <strong>Comparison incomplete: </strong>
                {comparison.unavailable_reason}{" "}
                <Link
                  href={`/shocklab?report=${encodeURIComponent(comparison.report_id)}`}
                  className="text-action"
                  style={{ display: "inline-flex", marginTop: 0 }}
                >
                  Open ShockLab to process a correction →
                </Link>
              </div>
            )}

            {comparison?.initiating_event && (
              <section
                className="card"
                style={{ marginTop: 18 }}
                aria-label="Initiating event summary"
              >
                <p className="kicker">
                  Initiating event · {comparison.initiating_event.outcome} ·{" "}
                  {comparison.initiating_event.event_id}
                </p>
                <h2>
                  {comparison.company_id} · {comparison.question}
                </h2>
                <p className="muted">
                  Cutoff {dateLabel(comparison.initiating_event.as_of)} · Recorded{" "}
                  {timestampLabel(comparison.initiating_event.created_at)} —{" "}
                  {comparison.initiating_event.reason}
                </p>
                {comparison.initiating_event.corroborating_document_ids.length > 0 && (
                  <p className="mono muted" style={{ fontSize: 12, marginTop: 6 }}>
                    Corroborated by:{" "}
                    {comparison.initiating_event.corroborating_document_ids.join(", ")}
                  </p>
                )}
              </section>
            )}

            {comparison && comparison.changed_claims.length > 0 && (
              <section
                className="card"
                style={{ marginTop: 20 }}
                aria-label="Changed claims comparison"
              >
                <h2>
                  Claim differences (v{comparison.from_version} vs v{comparison.to_version})
                </h2>
                <div className="panel-grid" style={{ marginTop: 12 }}>
                  {comparison.changed_claims.map((diff) => (
                    <article key={diff.claim_key} className="card">
                      <p className="kicker">
                        {diff.claim_key} ·{" "}
                        <span
                          className={
                            diff.status === "changed" || diff.status === "added"
                              ? "supported"
                              : diff.status === "withdrawn"
                                ? "rejected"
                                : "muted"
                          }
                        >
                          {diff.status}
                        </span>
                      </p>
                      <div className="vault-claim-grid" style={{ marginTop: 8 }}>
                        <div>
                          <p className="muted" style={{ fontSize: 12 }}>
                            Version v{comparison.from_version}
                          </p>
                          <p>
                            {diff.previous_statement ?? "Not present in this version."}
                          </p>
                          {diff.previous_value !== null && (
                            <p className="mono" style={{ marginTop: 4 }}>
                              {diff.previous_value}
                              {diff.unit ? ` (${diff.unit})` : "%"}
                            </p>
                          )}
                        </div>
                        <div>
                          <p className="muted" style={{ fontSize: 12 }}>
                            Version v{comparison.to_version}
                          </p>
                          <p>
                            {diff.current_statement ?? "Withdrawn in this version."}
                          </p>
                          {diff.current_value !== null && (
                            <p className="mono" style={{ marginTop: 4 }}>
                              {diff.current_value}
                              {diff.unit ? ` (${diff.unit})` : "%"}
                            </p>
                          )}
                        </div>
                      </div>
                      {diff.change_percentage_points !== null && (
                        <p className="supported" style={{ marginTop: 10 }}>
                          Net difference: {Number(diff.change_percentage_points) > 0 ? "+" : ""}
                          {diff.change_percentage_points} percentage points
                        </p>
                      )}
                    </article>
                  ))}
                </div>
              </section>
            )}

            {comparison?.left_snapshot && comparison?.right_snapshot && (
              <section
                className="card"
                style={{ marginTop: 20 }}
                aria-label="Growth calculation receipts"
              >
                <h2>Calculation receipts across versions</h2>
                <div
                  className="data-table-wrap"
                  tabIndex={0}
                  role="region"
                  aria-label="Vault version receipt comparison table"
                >
                  <table className="data-table">
                    <caption className="sr-only">
                      Side-by-side calculation receipt values between version v
                      {comparison.left_snapshot.version} and version v
                      {comparison.right_snapshot.version}
                    </caption>
                    <thead>
                      <tr>
                        <th scope="col">Version</th>
                        <th scope="col">Cutoff / Published</th>
                        <th scope="col" className="num">Previous operand</th>
                        <th scope="col" className="num">Current operand</th>
                        <th scope="col" className="num">Computed change</th>
                        <th scope="col">Source versions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[comparison.left_snapshot, comparison.right_snapshot].map((snap) => (
                        <tr key={`snap-${snap.version}`}>
                          <th scope="row" className="mono">
                            v{snap.version}
                          </th>
                          <td>
                            {snap.as_of || "Latest"} · {timestampLabel(snap.published_at)}
                          </td>
                          <td className="num">
                            {snap.growth_calculation.previous_value ?? "—"} (
                            {snap.growth_calculation.previous_period ?? "—"})
                          </td>
                          <td className="num">
                            {snap.growth_calculation.current_value ?? "—"} (
                            {snap.growth_calculation.current_period ?? "—"})
                          </td>
                          <td className="num">
                            {snap.growth_calculation.percentage_change !== null
                              ? `${snap.growth_calculation.percentage_change}%`
                              : "Unavailable"}
                          </td>
                          <td className="mono">
                            {snap.source_document_ids.join(", ") || "—"}
                            <br />
                            <Link
                              href={`/evidence?company=${encodeURIComponent(snap.company_id)}`}
                              className="text-action"
                              style={{ marginTop: 4, fontSize: 12 }}
                            >
                              Inspect receipts
                            </Link>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}

            {accessibleFallback &&
              (!comparison?.left_snapshot || !comparison?.right_snapshot) && (
                <section
                  className="card"
                  style={{ marginTop: 20 }}
                  aria-label="Accessible version snapshot"
                >
                  <p className="kicker">
                    Available snapshot v{accessibleFallback.version} ·{" "}
                    {accessibleFallback.data_mode}
                  </p>
                  <h2>{accessibleFallback.question}</h2>
                  <p className="muted">
                    Published {timestampLabel(accessibleFallback.published_at)} · As-of{" "}
                    {accessibleFallback.as_of || "Latest"}
                  </p>
                  {accessibleFallback.accepted_claims.map((clm) => (
                    <p key={clm.claim_id} style={{ marginTop: 8 }}>
                      {clm.candidate.statement}
                    </p>
                  ))}
                  <Link
                    href={`/evidence?company=${encodeURIComponent(accessibleFallback.company_id)}`}
                    className="secondary-btn"
                    style={{ marginTop: 12 }}
                  >
                    Inspect original source cells
                  </Link>
                </section>
              )}
          </>
        )}
      </div>
    </WorkspaceShell>
  );
}
