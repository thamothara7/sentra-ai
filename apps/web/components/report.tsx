import {
  ArrowUpRight,
  CircleAlert,
  FileSearch,
  TrendingUp,
  Check,
} from "lucide-react";
import type { ResearchReport } from "@/lib/research";
import { dateLabel, number } from "@/lib/research";

export type ReadingMode = "standard" | "plain" | "detailed";
export type ExplanationLanguage = "en" | "ta";

function formatValueWithUnit(value: number, unit: string): string {
  if (unit.startsWith("₹ ")) {
    return `₹${number(value)} ${unit.slice(2)}`;
  }
  return `${number(value)} ${unit}`;
}

function tamilScopeLabel(scope: "Consolidated" | "Standalone" | "Other"): string {
  if (scope === "Standalone") return "தனிப்பட்ட கணக்குகள்";
  if (scope === "Consolidated") return "ஒருங்கிணைந்த கணக்குகள்";
  return "பிற கணக்குகள்";
}

export function Report({
  report,
  date,
  readingMode = "standard",
  onReadingModeChange,
  language = "en",
  onLanguageChange,
  onInspect,
}: {
  report: ResearchReport;
  date: string;
  readingMode?: ReadingMode;
  onReadingModeChange?: (mode: ReadingMode) => void;
  language?: ExplanationLanguage;
  onLanguageChange?: (lang: ExplanationLanguage) => void;
  onInspect: () => void;
}) {
  const { revenue, document } = report;
  const receipt = revenue.status === "supported" ? revenue.receipt : null;
  const isTamil = language === "ta";
  const maxBar = receipt
    ? Math.max(
        Math.abs(receipt.previous.value),
        Math.abs(receipt.current.value),
        1,
      )
    : 1;
  return (
    <article className="report" aria-labelledby="report-title">
      <div className="report-heading">
        <div className="kicker">
          {document.issuer}
          <span className="slash">/</span>Report {report.version}
        </div>
        <h1 id="report-title">Annual performance</h1>
        <p className="muted">
          {document.scope} accounts{" "}
          {isTamil && (
            <span lang="ta">· {tamilScopeLabel(document.scope)} </span>
          )}
          <span aria-hidden="true">·</span> As of {dateLabel(date)}
          <span aria-hidden="true"> · </span>
          {report.mode}
          {report.executionMode
            ? ` · ${report.executionMode === "authorized_live" ? "Authorized live model" : "Deterministic fixture synthesis"}`
            : ""}
        </p>
        {(onReadingModeChange || onLanguageChange) && (
          <div
            role="group"
            aria-label="Reading mode and language"
            style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 12 }}
          >
            {onReadingModeChange &&
              (
                [
                  ["standard", "Standard"],
                  ["plain", "Plain language"],
                  ["detailed", "Detailed IDs"],
                ] as const
              ).map(([mode, label]) => (
                <button
                  key={mode}
                  type="button"
                  className="secondary-btn"
                  aria-pressed={readingMode === mode}
                  style={{
                    height: 30,
                    fontSize: 12,
                    borderColor:
                      readingMode === mode ? "var(--accent)" : undefined,
                    color: readingMode === mode ? "var(--accent)" : undefined,
                  }}
                  onClick={() => onReadingModeChange(mode)}
                >
                  {label}
                </button>
              ))}
            {onLanguageChange && (
              <button
                type="button"
                className="secondary-btn"
                aria-pressed={isTamil}
                style={{
                  height: 30,
                  fontSize: 12,
                  borderColor: isTamil ? "var(--accent)" : undefined,
                  color: isTamil ? "var(--accent)" : undefined,
                }}
                onClick={() => onLanguageChange(isTamil ? "en" : "ta")}
              >
                {isTamil ? "தமிழ் (EN fallback)" : "தமிழ்"}
              </button>
            )}
          </div>
        )}
        {isTamil && (
          <p lang="ta" className="muted" style={{ fontSize: 13, marginTop: 8 }}>
            தமிழ் விளக்கம்: {tamilScopeLabel(document.scope)} அடிப்படையில் வருவாய் வளர்ச்சி (ஆதரிக்கப்பட்ட கணக்கீடு) மற்றும் திறந்த கேள்வி காட்டப்பட்டுள்ளன. மூல ஆவண உரையும் எண்களும் ஆங்கிலத்தில் (English fallback) மாற்றமின்றி காட்டப்படுகின்றன.
          </p>
        )}
        {readingMode === "plain" && (
          <p className="muted" style={{ fontSize: 13, marginTop: 8 }}>
            Plain-language guide: <strong>{document.scope}</strong> means{" "}
            {document.scope === "Standalone"
              ? "the parent legal entity on its own (excluding subsidiaries)"
              : "the parent company and all subsidiaries combined into one set of accounts"}
            . Percentage growth compares how much higher or lower the newer period&apos;s revenue is relative to the prior period, and <strong>percentage points</strong> measure the arithmetic difference between two percentages when a report is revised (e.g., 20% to 15% is −5 percentage points).
          </p>
        )}
        {readingMode === "detailed" && (
          <p className="mono muted" style={{ fontSize: 12, marginTop: 8 }}>
            Report {report.id} · Document {document.id} ({document.version}) · Claim{" "}
            {revenue.claimId}
            {receipt ? ` · Receipt ${receipt.id} (${receipt.formulaVersion})` : ""}
            {report.runId ? ` · Run ${report.runId} (${report.executionMode ?? "fixture_only"})` : ""}
          </p>
        )}
      </div>
      <section
        id="finding"
        className="finding section"
        tabIndex={-1}
        aria-labelledby="finding-title"
      >
        <div className="section-title">
          <h2 id="finding-title">
            {isTamil ? (
              <>
                Revenue growth · <span lang="ta">வருவாய் வளர்ச்சி</span>
              </>
            ) : (
              "Revenue growth"
            )}
          </h2>
          <span className={receipt ? "status supported" : "status review"}>
            {receipt ? <Check size={14} /> : <CircleAlert size={14} />}
            {receipt ? "Supported calculation" : "Insufficient evidence"}
          </span>
        </div>
        {receipt ? (
          <>
            <div className="metric">
              {number(receipt.percentage)}
              <span>%</span>
            </div>
            <p className="lead">
              Revenue {receipt.percentage < 0 ? "declined" : "grew"} from{" "}
              {formatValueWithUnit(receipt.previous.value, receipt.unit)} to{" "}
              {formatValueWithUnit(receipt.current.value, receipt.unit)}.
            </p>
          </>
        ) : (
          <p className="lead unavailable">
            Growth is unresolved. The cited figures could not be located.
          </p>
        )}
        <button id="finding-citation" className="citation" onClick={onInspect}>
          <FileSearch size={16} />
          View revenue growth evidence <ArrowUpRight size={15} />
        </button>
      </section>
      {receipt && (
        <section
          className="section"
          id="annual-revenue"
          tabIndex={-1}
          aria-labelledby="revenue-title"
        >
          <div className="section-title">
            <h2 id="revenue-title">Annual revenue</h2>
            <span className="unit">{receipt.unit}</span>
          </div>
          <table className="revenue-table">
            <caption className="sr-only">
              {document.scope} revenue comparison in {receipt.unit}
            </caption>
            <thead className="sr-only">
              <tr>
                <th scope="col">Period</th>
                <th scope="col">Relative amount</th>
                <th scope="col">Revenue ({receipt.unit})</th>
              </tr>
            </thead>
            <tbody>
              {[receipt.previous, receipt.current].map((cell) => (
                <tr key={cell.id}>
                  <th scope="row">{cell.column}</th>
                  <td>
                    <div aria-hidden="true" className="bar-track">
                      <div
                        className="bar-fill"
                        style={{
                          width: `${(100 * Math.max(0, Math.abs(cell.value))) / maxBar}%`,
                        }}
                      />
                    </div>
                  </td>
                  <td>{number(cell.value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      <section
        id="questions"
        tabIndex={-1}
        className="section question"
        aria-labelledby="questions-title"
      >
        <div className="section-title">
          <h2 id="questions-title">Open question</h2>
          {report.profitability ? (
            <span className="review status">
              <CircleAlert size={14} /> Insufficient evidence
            </span>
          ) : (
            <span className="supported status">
              <Check size={14} /> Evidence gaps resolved
            </span>
          )}
        </div>
        {report.profitability ? (
          <>
            <h3>{report.profitability.question || "Did profitability improve?"}</h3>
            <p className="muted">{report.profitability.reason}</p>
            {report.profitability.neededEvidence && (
              <p className="muted">
                Needed evidence: {report.profitability.neededEvidence}
              </p>
            )}
          </>
        ) : (
          <p className="muted">
            No unresolved evidence gaps were recorded for this published snapshot.
          </p>
        )}
      </section>
    </article>
  );
}

export function SourceOverview({
  report,
  onInspect,
}: {
  report: ResearchReport;
  onInspect: () => void;
}) {
  const { document, revenue } = report;
  return (
    <aside className="source-overview side-pane" aria-label="Report source">
      <div className="pane-title">
        <FileSearch size={17} />
        <h2>Report source</h2>
      </div>
      <div className="paper">
        <div className="paper-top">
          <span className="mono">{document.issuer}</span>
        </div>
        <h3>{document.title}</h3>
        <div className="paper-rule" />
        <p>{document.scope} financial statements</p>
        <div className="paper-footer">
          <span>
            {report.mode === "DEMO DATA" ? "Synthetic filing" : "Authorized filing"}
          </span>
          <span>{document.version}</span>
        </div>
      </div>
      <dl className="meta">
        <div>
          <dt>Published</dt>
          <dd>{dateLabel(document.publishedAt)}</dd>
        </div>
        <div>
          <dt>First observed</dt>
          <dd>{dateLabel(document.observedAt)}</dd>
        </div>
        <div>
          <dt>Location</dt>
          <dd>
            {revenue.status === "supported"
              ? `Page ${revenue.receipt.locator.page} · Table ${revenue.receipt.locator.table}`
              : "Unavailable"}
          </dd>
        </div>
      </dl>
      <button id="source-citation" onClick={onInspect} className="text-action">
        Inspect citation <ArrowUpRight size={15} />
      </button>
      <div className="source-note">
        <TrendingUp size={16} />{" "}
        <span>Referenced by the revenue growth finding.</span>
      </div>
    </aside>
  );
}
