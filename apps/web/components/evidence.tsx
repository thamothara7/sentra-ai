import { useEffect, useRef } from "react";
import { CircleAlert, FileSearch, X } from "lucide-react";
import { keepTabInDialog } from "./dialog-keyboard";
import { timestampLabel, number, type ResearchReport } from "@/lib/research";

export function Evidence({
  report,
  modal,
  onClose,
  onRetry,
}: {
  report: ResearchReport;
  modal: boolean;
  onClose: () => void;
  onRetry?: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    const element = dialog.current;
    if (modal) element?.showModal();
    heading.current?.focus({ preventScroll: true });
    return () => element?.close();
  }, [modal]);

  const { document, revenue } = report;
  const content = (
    <>
      <div className="pane-title">
        <FileSearch size={17} />
        <h2 id="inspector-heading" tabIndex={-1} ref={heading}>
          Evidence inspector
        </h2>
        <button
          className="icon-button close"
          aria-label="Close evidence inspector"
          onClick={onClose}
        >
          <X size={18} />
        </button>
      </div>
      <div className="inspect-head">
        <span className="kicker">
          {document.issuer} <span className="slash">/</span> Report{" "}
          {report.version}
        </span>
        <h3>Revenue growth</h3>
        <span className="demo">{report.mode}</span>
      </div>
      {revenue.status === "supported" ? (
        <>
          <section className="detail-section">
            <h4>Cited filing cells</h4>
            <p className="muted">
              {document.title} · page {revenue.receipt.locator.page}, table{" "}
              {revenue.receipt.locator.table}
            </p>
            <table className="cells">
              <caption className="sr-only">
                Cited cells in {document.scope} results ({revenue.receipt.unit})
              </caption>
              <thead>
                <tr>
                  <th scope="col">{revenue.receipt.unit}</th>
                  <th scope="col">{revenue.receipt.previous.column}</th>
                  <th scope="col">{revenue.receipt.current.column}</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <th scope="row">{revenue.receipt.locator.row}</th>
                  <td>{number(revenue.receipt.previous.value)}</td>
                  <td>{number(revenue.receipt.current.value)}</td>
                </tr>
              </tbody>
            </table>
            <details className="cell-details">
              <summary>Cell references</summary>
              <dl className="meta">
                {[revenue.receipt.previous, revenue.receipt.current].map(
                  (cell) => (
                    <div key={cell.id}>
                      <dt>{cell.column}</dt>
                      <dd>
                        {cell.id}
                        <br />
                        Period ended {cell.periodEnd}
                      </dd>
                    </div>
                  ),
                )}
              </dl>
            </details>
          </section>
          <section className="detail-section">
            <h4>Calculation</h4>
            <div className="formula">
              ({number(revenue.receipt.current.value)} −{" "}
              {number(revenue.receipt.previous.value)}) ÷{" "}
              {number(revenue.receipt.previous.value)} × 100
              <br />
              <strong>= {number(revenue.receipt.percentage)}%</strong>
            </div>
            <p className="formula-id">{revenue.receipt.formulaVersion}</p>
            {(revenue.receipt.previous.excerptRestricted ||
              revenue.receipt.current.excerptRestricted) && (
              <p className="muted">
                Source excerpt display is restricted by provider rights; verified figures and cell locators remain inspectable.
              </p>
            )}
          </section>
        </>
      ) : (
        <section className="detail-section">
          <h4 className="review flex items-center gap-2">
            <CircleAlert size={16} />
            Source unavailable
          </h4>
          <p>{revenue.reason}</p>
          <p className="formula-id">{revenue.referenceId}</p>
          <div style={{ display: "flex", gap: 8, marginTop: 10, flexWrap: "wrap" }}>
            {onRetry && (
              <button
                type="button"
                className="secondary-btn"
                onClick={onRetry}
              >
                Retry evidence fetch
              </button>
            )}
            <button type="button" className="secondary-btn" onClick={onClose}>
              Return to finding
            </button>
          </div>
        </section>
      )}
      <section className="detail-section">
        <h4>Source details</h4>
        <dl className="meta">
          <div>
            <dt>Source version</dt>
            <dd>
              {document.id} / {document.version}
            </dd>
          </div>
          <div>
            <dt>Scope</dt>
            <dd>{document.scope}</dd>
          </div>
          <div>
            <dt>Published</dt>
            <dd>{timestampLabel(document.publishedAt)}</dd>
          </div>
          <div>
            <dt>First observed</dt>
            <dd>{timestampLabel(document.observedAt)}</dd>
          </div>
          <div>
            <dt>Usage</dt>
            <dd>{document.usage}</dd>
          </div>
          {document.sourceUrl && (
            <div>
              <dt>Source URL</dt>
              <dd>
                {/^https?:\/\//i.test(document.sourceUrl) ? (
                  <a
                    href={document.sourceUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-action"
                    style={{ marginTop: 0, fontSize: 13 }}
                  >
                    {document.sourceUrl}
                  </a>
                ) : (
                  document.sourceUrl
                )}
              </dd>
            </div>
          )}
        </dl>
      </section>
    </>
  );
  if (modal)
    return (
      <dialog
        ref={dialog}
        onKeyDown={keepTabInDialog}
        aria-labelledby="inspector-heading"
        className="sheet inspector"
        onCancel={(event) => {
          event.preventDefault();
          onClose();
        }}
      >
        {content}
      </dialog>
    );
  return (
    <aside
      aria-labelledby="inspector-heading"
      className="side-pane inspector"
      onKeyDown={(event) => {
        if (event.key === "Escape") onClose();
      }}
    >
      {content}
    </aside>
  );
}
