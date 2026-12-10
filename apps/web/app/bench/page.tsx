import { WorkspaceShell } from "@/components/workspace-shell";
import { backendOfflineMessage, serverApiFetch } from "@/lib/sentra-api-server";

export const dynamic = "force-dynamic";

interface CaseResult {
  case_id: string;
  capability: string;
  expected: string;
  actual: string;
  passed: boolean;
  latency_ms: number;
  expected_locator: string | null;
  observed_locator: string | null;
}

interface BenchReport {
  benchmark: string;
  measured_at: string;
  corpus: string;
  data_mode: string;
  case_count: number;
  passed: number;
  failed: number;
  abstention_cases: number;
  abstentions_observed: number;
  latency_ms_total: number;
  by_capability: Record<string, { passed: number; total: number }>;
  model_usage: { execution_mode: string; calls_used: number; provider_id: string };
  external_model_calls: number;
  external_model_cost_usd: string;
  cases: CaseResult[];
}

export default async function BenchPage() {
  let report: BenchReport | null = null;
  let error: string | null = null;
  try {
    report = await serverApiFetch<BenchReport>("/api/evaluation/sentrabench");
  } catch (cause) {
    error = backendOfflineMessage(cause);
  }
  const measuredAt = report
    ? new Intl.DateTimeFormat("en-IN", {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: "Asia/Kolkata",
      }).format(new Date(report.measured_at))
    : null;
  return (
    <WorkspaceShell
      currentRoute="/bench"
      routeLabel="SentraBench"
      modeLabel={report?.data_mode ?? "DEMO DATA"}
      backendLabel={report ? "Measured API report" : "Backend offline"}
      skipLabel="Skip to SentraBench"
    >
      <div id="main-content" tabIndex={-1} className="page-body">
        <header className="page-header">
          <div>
            <p className="kicker">Measured evaluation</p>
            <h1>SentraBench</h1>
            <p className="muted">
              Hand-checked synthetic Indian-format cases across evidence, security, calculations and versioning.
            </p>
          </div>
        </header>
        {report ? (
          <>
            <section className="card">
              <h2>{report.benchmark}</h2>
              <p>{report.passed} of {report.case_count} cases passed · {report.failed} failed</p>
              <p className="muted">
                {report.corpus} · {report.data_mode}
              </p>
              <p className="muted">
                Measured <time dateTime={report.measured_at}>{measuredAt} IST</time>
              </p>
              <p className="muted">
                Abstentions {report.abstentions_observed}/{report.abstention_cases} · Sum of case latencies {report.latency_ms_total} ms
              </p>
              <p className="muted">
                {report.model_usage.calls_used} fixture model calls · {report.external_model_calls} external model calls · External model cost ${report.external_model_cost_usd}
              </p>
              <p className="muted">
                This small synthetic suite measures defined API outcomes. It is not a live Indian-filing accuracy estimate.
              </p>
            </section>
            <section className="card" style={{ marginTop: 20 }}>
              <h2>Cases by capability</h2>
              <p className="muted">Scroll the table horizontally to see all columns.</p>
              <div className="data-table-wrap" tabIndex={0} role="region" aria-label="Benchmark capability table">
                <table className="data-table">
                  <caption className="sr-only">SentraBench case pass counts grouped by capability</caption>
                  <thead><tr><th scope="col">Capability</th><th scope="col">Passed</th><th scope="col">Total</th></tr></thead>
                  <tbody>
                    {Object.entries(report.by_capability).map(([name, count]) => (
                      <tr key={name}><th scope="row">{name.replaceAll("_", " ")}</th><td>{count.passed}</td><td>{count.total}</td></tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
            <section className="card" style={{ marginTop: 20 }}>
              <h2>Case results</h2>
              <p className="muted">Scroll the table horizontally to compare expected and observed outcomes.</p>
              <div className="data-table-wrap" tabIndex={0} role="region" aria-label="Benchmark case results table">
                <table className="data-table">
                  <caption className="sr-only">SentraBench individual benchmark cases, expected and observed outcomes</caption>
                  <thead><tr><th scope="col">Case</th><th scope="col">Capability</th><th scope="col">Expected</th><th scope="col">Observed</th><th scope="col">Result</th><th scope="col">Latency (ms)</th><th scope="col">Locator</th></tr></thead>
                  <tbody>
                    {report.cases.map((item) => (
                      <tr key={item.case_id}>
                        <th scope="row">{item.case_id}</th><td>{item.capability.replaceAll("_", " ")}</td><td>{item.expected}</td><td>{item.actual}</td>
                        <td>{item.passed ? "Passed" : "Failed"}</td><td>{item.latency_ms}</td>
                        <td>{item.expected_locator ?? "—"}{item.observed_locator && item.expected_locator !== item.observed_locator ? ` · Observed ${item.observed_locator}` : ""}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          </>
        ) : (
          <p className="alert-box error" role="alert">{error}</p>
        )}
      </div>
    </WorkspaceShell>
  );
}
