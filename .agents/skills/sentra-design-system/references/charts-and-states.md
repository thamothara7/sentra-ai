# Charts, Tables, and Real API States

1. **Accessible tables & visual bars**:
   - Every data table declares a `<caption>` (visible or `.sr-only`), `<th scope="col">` / `<th scope="row">`, units in headers, and wraps wide tables in `<div className="data-table-wrap" tabIndex={0} role="region" aria-label="...">`.
   - Inline revenue comparison bars mark the decorative track `aria-hidden="true"` alongside the semantic HTML table so screen readers and keyboard users inspect identical numbers.
2. **Evidence & data-mode badges**:
   - Always expose `DEMO DATA`, `GENUINE FILING`, `MIXED`, or `PAPER SIMULATION` visibly in the toolbar and card kickers.
   - Distinguish source eligibility (`eligible` / `quarantined` / `rejected`), fact audit status (`Source cell checked` / `Unreviewed candidate` / `Demo candidate`), sentiment polarity, and claim verification (`supported` / `insufficient_evidence` / `rejected`).
3. **Real API & SSE states**:
   - Expose provider outages/unconfigured state (`/api/sources/status`) in the vintage bar and `/evidence#sources`.
   - Surface `SENTRA_API_ORIGIN` configuration guidance when the backend is unreachable in production while keeping the Phase 2 synthetic fixture fallback explicit on `/`.
   - Drive Council progress from persisted SSE events (`Last-Event-ID` reconnect) and surface `422` / `403` / `503` failures in `role="alert"` without publishing reports.
