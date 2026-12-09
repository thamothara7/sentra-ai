# Prompts for building Sentra

Select one numbered phase per session. Paste the common instruction followed by the paragraph for that phase. Each paragraph ends with an observable completion condition. For a solo hackathon build, keep Phase 2 to the shell and inspector. Bring the verified backend path through Phase 5 before expanding the interface.

**Common instruction**

> Read AGENTS.md, docs/ARCHITECTURE.md and docs/PROGRESS.md. Inspect the repository and preserve existing behavior. Complete the selected phase through its normal entry point. Use labelled fixtures for repeatable tests and surface unavailable providers. Record commands, observed results, files changed and remaining dependencies in docs/PROGRESS.md. Link any evidence that a reviewer needs to reproduce the result.

### Phase 0 — Project foundation

> Reconcile the project brief with the repository. Document the reader's journey, nine module boundaries, source permissions, security assumptions, design direction and staged acceptance checks. Distinguish proposals from working features. Finish when a contributor can trace one example and identify the first runnable milestone from the README.

### Phase 1 — Product design

> Read docs/DESIGN.md. Use UI/UX Pro Max if available to explore the Research Desk and ShockLab. Write docs/UX_FLOWS.md, docs/COMPONENTS.md and docs/WIREFRAMES.md. Cover Overview, Research Desk, Company Workspace, Council, Evidence Explorer and Graph, Intelligence Feed and Quarantine, Forecast, Risk, ShockLab, Vault, SentraBench and Settings. For each, define the user goal, first action, reading order, empty/loading/error states and mobile behavior. Detail the two journeys from a claim to a table cell and from a shock to a version difference. Show keyboard flow at desktop and phone sizes. Finish with wireframes for both journeys and reusable tokens in docs/DESIGN.md.

### Phase 2 — Frontend foundation

> Use the design brief and frontend-design when available. Set up apps/web with Next.js App Router, TypeScript and Tailwind. Build the shell, company and date selection, report reading pane and accessible citation inspector first. Use one typed fixture provider. Label the visible report DEMO DATA. Add a missing-source case. Keep navigation limited to functioning destinations. Inspect the two layouts in a browser. Pass type checks, lint, production build and a keyboard test that opens a citation, reads its cell and restores focus.

### Phase 3 — Backend and Atlas

> Create a Python backend with FastAPI, Pydantic, SQLite and a locked environment. Start with an authorized file import and a manifest. Preserve raw version hash, issuer, reporting scope, period, publication/observation times, unit, scale and precise locator. Support one genuine import with documented permissions plus a synthetic test twin. Provide health, source status, company and evidence endpoints. Check duplicate import, malformed input, unknown publication time and provider failure. Finish when a reviewer can import a document twice and retrieve one version with two hand-checked facts.

### Phase 4 — Shield, Lens and Verifier

> Enforce the trust boundaries in docs/SECURITY.md. Add eligibility decisions, lexical passage search, structured fact lookup and a persisted claim graph. Scope retrieval by issuer and cutoff before ranking. Separate candidate claims from backend decisions. Verify entity, period, units, scope, numerical agreement and the cited statement. Complete one supported example and negative cases for a wrong-year citation, unsupported rumour and unrelated source. Include a genuine negative disclosure that should pass. Record both mistaken acceptances and mistaken quarantines. Defer semantic search until there is a measured baseline.

### Phase 5 — Council and the first end-to-end report

> Give a bull, bear and skeptic the same eligible bundle and a deterministic growth calculation. Add a judge and a provider adapter with typed outputs, timeout, call budget, checkpoint and at most one revision. Present arguments and evidence IDs. Pass the final rendered claims through Verifier. Persist the report, model identifiers, outputs and source snapshot. Emit ordered progress events. Exercise an authorized model call when available and record fixture-only runs separately. Finish when the research API produces an inspectable report and the failure path handles insufficient evidence or an unavailable model without claiming success.

### Phase 6 — Quant, Forecast and Risk

> Extend the numerical receipts to growth, margins, returns, volatility and drawdown. Define the forecast event, horizon and eligible labels before fitting models. Fit a historical-frequency baseline and logistic regression using chronological folds, a horizon-aware gap and calibration data disjoint from evaluation. Report held-out Brier score, coverage, sample size and abstentions. Add paper position limits and a reproducible stress scenario. Verify each calculation against a hand-worked case, including zero denominators, missing prices and inconsistent periods.

### Phase 7 — Vault and ShockLab

> Persist immutable versions and process submissions idempotently through Atlas and Shield. Exercise a verified correction, an unsupported rumour, an instruction-bearing document and a hypothetical macro event. Rerun affected dependants or record why a full rerun was necessary. Compare the affected claim IDs, calculation receipts and versions. Confirm that a replayed submission cannot create duplicate reports, a quarantined submission leaves factual outputs intact and a scenario result stays labelled after reload.

### Phase 8 — Full-stack integration

> Connect the Research Desk, Council, evidence, forecasts, simulations and ShockLab to the typed API. Drive progress from persisted SSE events. Reconnect after a dropped stream using its last event ID and fetch the durable final report. Expose provider errors and data vintage. Exercise company selection, report creation, citation inspection, shock submission and version comparison in one browser test. Run backend tests and a frontend production build. Document any screens that still require fixtures.

### Phase 9 — Design and accessibility audit

> Use Impeccable for focused critique and Vercel guidance for interaction and React performance review. Inspect 1440×900, 1280×800, 768×1024 and 390×844. Test keyboard navigation, zoom, reduced motion, focus restoration and accessible alternatives to tables or graphs that require pointer input. Run axe and manually check a reader can identify the source, period and reason for quarantine. Save screenshots and a before/after issue log in docs/UI_AUDIT.md. Record the browser, viewport and actual results.

### Phase 10 — SentraBench and submission

> Start with hand-labelled Indian financial cases covering citations, calculations, temporal leakage, quarantine, genuine evidence and version changes. Record the expected locator and decision for each case. Report case counts, denominators, abstentions, latency and cost per run. Use appropriately permitted external benchmarks for additional checks. FinanceBench's public sample has 150 examples and serves a different corpus. Compare the submission with the actual handbook, prepare a demo script and document reproducible setup, data restrictions, models, assistant use and limitations. Verify any authorized deployment in a browser before recording its URL. [FinanceBench](https://github.com/patronus-ai/financebench)

**Optional skill prompt after the design is settled**

> Use skill-creator to package docs/DESIGN.md as a repository skill at .agents/skills/sentra-design-system/. Keep SKILL.md concise, point to the design source of truth and add agents/openai.yaml plus references for tokens, interactions, charts and accessibility. Cover evidence status, mobile and keyboard behavior, reduced motion, real API states and screenshot checks. Validate the package and verify discovery in a fresh session. Keep it free of executable hooks and unnecessary scripts.
