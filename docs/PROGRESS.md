# Implementation status

## Phase 0 — December 9, 2026

- Inspected the starting repository. It contained a one-line README.
- Added product requirements, architecture, a source registry, security boundaries, a UI brief, project instructions and phase prompts. These are design artifacts.
- Verified that the OpenAI installer placed Playwright Interactive in the developer's personal Codex skills directory. Other contributors need their own setup. Browser execution and frontend skills have not been benchmarked on Sentra.
- No application code, model connection, data import, security evaluation, deployment or browser journey has been completed. Application test and build commands will be added alongside their implementations.

## Phase 1 — December 9, 2026

Completed the product design and updated the README. The deliverables are docs/UX_FLOWS.md (14 destinations and review views), docs/COMPONENTS.md (shared UI behavior and fixture fields), docs/DESIGN.md (theme tokens and responsive rules) and docs/WIREFRAMES.md with four labelled static images in docs/wireframes/.

Design research used a temporary checkout of UI/UX Pro Max at revision `9ea32acb021f2a8cc1389cc941f9219c75d16e8e`. Ran `python3 src/ui-ux-pro-max/scripts/search.py "financial research analytics workspace" --design-system --density 8 -p Sentra -f markdown` there. The result suggested a workspace with a detail pane. Two `--domain ux` queries for modal focus restoration and form validation informed the keyboard and recovery specifications.

| Verification performed | Observed result |
| --- | --- |
| Rendered temporary static layouts using Chromium headless shell with `--screenshot` at `--window-size=1440,900` and `--window-size=390,844`. Opened each resulting PNG for visual inspection. | Both layouts show the demo label. The filing cells and units fit on phone, and both report versions are legible within each revised metric. |
| Used inline `python3` checks to resolve relative Markdown references, inspect PNG headers and validate the screen matrix. | 22 local references across 12 Markdown documents resolved. Four images matched the specified pixel dimensions. Each of the 14 screen rows contained all seven fields. |
| Calculated luminance contrast from the hex token pairs in docs/DESIGN.md using inline Python. | Minimum tested text ratios were 6.05:1 in dark mode and 5.49:1 in light mode. Minimum tested outline-to-surface ratios were 4.00:1 and 4.10:1 respectively. |
| Ran `git diff --check` during review. | No whitespace errors reported. |

These checks cover design artifacts. Keyboard behavior, screen reader output, responsive application behavior and usability with readers await the runnable frontend.

## Phase 2 — December 9, 2026

The Research Desk now runs from `apps/web` with Next.js App Router, TypeScript, Tailwind CSS and locally packaged Geist fonts. One typed provider supplies the report, chart, source overview and calculation receipt. The company and cutoff travel in the URL. Eligibility requires both publication and observation by the end of the selected day in India.

The desk starts with the supported revenue finding and an unresolved profitability question. The citation opens a complementary pane on desktop or a modal on smaller screens. Both expose the two cells, period ends, formula, version, publication and observation times, and fixture usage. Company B exercises a missing locator. The sidebar and searchable navigation link only to available sections. Theme selection persists across reloads.

| Verification from apps/web | Result |
| --- | --- |
| `npm ci --no-audit --no-fund` | Reinstalled the locked dependencies on Node 26.8.2. npm warns about ESLint 9's support status. The React ESLint plugin currently declares compatibility through ESLint 9. |
| `npm run lint`, `npm run typecheck`, `npm run build` | Passed, including production compilation and route generation. |
| `npx playwright install chromium --only-shell` and `npm run test:e2e` | Six tests passed against the production server. Desktop and phone cover keyboard citation inspection, focus restoration, missing-source handling, date eligibility, navigation and persisted themes. The phone test checks Tab and Shift+Tab containment. |
| axe scans within the browser suite | Zero reported violations in the scanned dark inspector and light report on both viewports. Hands-on screen-reader validation is pending. |
| Additional Playwright exploration against `npm run start` | Confirmed cell expansion, focus return and no page-level horizontal overflow at widths 1440, 1280, 768, 390 and 320 px. Invalid-date recovery returned to the default report. No uncaught page exceptions during this pass. |

Production captures: [desktop report](screenshots/report-desktop.png), [desktop evidence](screenshots/inspector-desktop.png), [phone report](screenshots/report-phone.png), [phone evidence](screenshots/inspector-phone.png). Browser validation ran through the project's Playwright runner because the interactive REPL's Chromium launch was denied by its host. Data and verification decisions in this phase are synthetic fixtures.

## Phase 3 — December 9, 2026

Implemented the Python 3.12 backend in `apps/api` using FastAPI, Pydantic v2, SQLite (WAL mode and foreign keys), `pdfplumber`, `beautifulsoup4`, `httpx`, and locked dependencies via `uv.lock`.

- **Atlas & storage (`src/sentra_api/atlas/`, `src/sentra_api/storage/`)**: Enforces authorized `SourceManifest` validation with timezone-aware timestamps, separate per-action permissions (`retrieval`, `retention`, `excerpt_display`, `model_processing`, `public_export`), SHA-256 content-addressed read-only raw byte storage, idempotency conflict detection (`409`), content-hash deduplication on repeated imports, deterministic HTML/PDF/JSON table and passage extraction with exact locators (`page`, `table`, `row`, `column`, `cell_id`), `Decimal` numeric storage, explicit `unknown` publication-time handling (excluded from point-in-time cutoffs by default), restricted excerpt redaction, and hand-checked fact assertion verification.
- **Provider boundary & SEC EDGAR Form 6-K adapter**: `RemoteSourceFetcher` enforces HTTPS, blocks private/loopback SSRF targets, checks an explicit host allowlist, requires `SENTRA_SEC_USER_AGENT` for `*.sec.gov`, applies bounded timeouts and retries, and records provider failures (`unavailable`, `unconfigured`) in SQLite. Added `import_infosys_6k_from_sec` and `apps/api/manifests/infosys-sec-6k.template.json` for Infosys Limited (`CIK 0001067491`).
- **API & CLI (`src/sentra_api/api/`, `src/sentra_api/cli.py`)**: Added `/health`, `/api/health`, `/api/sources/status`, `/api/imports`, `/api/imports/multipart`, `/api/imports/fetch`, `/api/imports/sec-6k`, `/api/companies`, `/api/companies/{company_id}`, `/api/documents/{document_version_id}`, `/api/evidence`, and `/api/evidence/{fact_id}`, plus the `sentra-atlas` CLI.
- **Synthetic test twin**: Added `apps/api/fixtures/synthetic_twin/` (`manifest.json`, `filing.html`, `manifest_unknown_pub.json`) mirroring Company A FY25 (`1,000`) and FY26 (`1,200`) ₹ crore consolidated revenue on page 14, table 2.

| Verification | Observed result |
| --- | --- |
| `uv --directory apps/api lock` and `uv --directory apps/api sync --frozen` | Locked 42 packages and installed 41 packages (plus `sentra-api`) into `apps/api/.venv` on CPython 3.12.14. |
| `apps/api/.venv/bin/ruff check --config apps/api/pyproject.toml apps/api/src apps/api/tests` | Passed (`All checks passed!`). |
| `apps/api/.venv/bin/mypy --config-file apps/api/pyproject.toml apps/api/src apps/api/tests` | Passed with `--strict` (`Success: no issues found in 31 source files`). |
| `apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests -v` | 11 passed in 0.32s covering duplicate import (1 version, 2 hand-checked facts), PDF table extraction, restricted excerpts, unknown publication time exclusion, malformed inputs, unauthorized permissions, idempotency conflict, provider timeout/503/SSRF/missing-UA failures, CLI workflow, and mocked SEC 6-K multi-row header import (`replay` vs `public` cutoff modes). |
| `apps/api/.venv/bin/sentra-atlas --data-dir /tmp/sentra-smoke import-doc ...` (run twice) + `evidence` | First import created `demo-a-results-v1-13632922afbe` with 2 hand-checked facts; second import returned `status: "duplicate"`, `created: false`; `evidence` on `2026-05-21` returned both facts with exact locators and `DEMO DATA` mode. |
| Live HTTP probe of candidate genuine sources (`data.sec.gov`, `infosys.com`, `itcportal.com`, `rbi.org.in`) | `infosys.com` returned `Access Denied` (Akamai) and `itcportal.com` returned `406 - Not Acceptable` (AppTrana). `data.sec.gov` returned `"Undeclared Automated Tool"` when sent git `noreply` emails (`57949635+thamothara7@users.noreply.github.com`, `thamothara7@users.noreply.github.com`) because SEC Fair Access Policy requires a real declared contact email. `rbi.org.in/scripts/Disclaimer.aspx` returned HTTP 200. |

## Phase 4 — December 9, 2026

Implemented Shield, Lens, Verifier, and the persisted SQLite Evidence Graph in `apps/api`:

- **Shield (`src/sentra_api/shield/`, `/api/shield/*`)**: Automatically evaluates every imported document version across trust boundaries (permissions, publication-time availability, `unverified_rumour` corroboration, syndication grouping by `source_origin_id`, and prompt-injection screening) while keeping financial `sentiment_polarity` separate from eligibility. Supports reviewer audit overrides and tracks `mistaken_quarantines_count` and `mistaken_acceptances_count`.
- **Lens (`src/sentra_api/lens/`, `POST /api/lens/retrieve`)**: Scopes eligible, known-publication-time documents strictly by `company_id`, `reporting_scope`, and `as_of` cutoff (`replay` or `public`) **before** computing Okapi BM25 scores over passages and returning structured facts, `independent_origin_count`, and excluded/quarantined notices. Semantic/vector search remains deferred until a measured lexical baseline exists (`semantic_search_enabled: false`).
- **Verifier & Evidence Graph (`src/sentra_api/verifier/`, `/api/verifier/*`, `/api/graph/*`)**: Separates untrusted `CandidateClaim` submissions (`candidate_claims`) from backend `VerificationDecision` records (`verification_decisions`), verifying `eligibility`, `entity`, `scope`, `period` (including wrong-year statement checks), `units`, `numerical_agreement` (`pct_growth_v1` `Decimal` receipts), and `statement_entailment`. Persists nodes and directed edges (`DERIVED_FROM`, `SUPPORTS`, `CONTRADICTS`, `VERIFIED_BY`) in SQLite `graph_nodes`/`graph_edges` with BFS impact traversal (`/api/graph/affected`).

| Verification | Observed result |
| --- | --- |
| `apps/api/.venv/bin/ruff check --config apps/api/pyproject.toml apps/api/src apps/api/tests` | Passed (`All checks passed!`). |
| `apps/api/.venv/bin/mypy --config-file apps/api/pyproject.toml apps/api/src apps/api/tests` | Passed (`Success: no issues found in 46 source files`). |
| `apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests -v` | 14 passed, adding coverage for supported 20% growth claim + graph traversal, wrong-year citation rejection, unsupported rumour quarantine, cross-entity rejection, scope/unit mismatch, insufficient profitability evidence, instruction injection quarantine, 5-copy syndication counting as 1 independent origin, project-authored negative disclosure acceptance (`-12%` calculation and narrative passage), pre-cutoff BM25 scoping, and mistaken-quarantine/mistaken-acceptance tracking. |

## Phase 5 — December 9, 2026

Implemented Quant growth calculations, Council multi-role synthesis, SQLite checkpoints, bounded model provider adapters, and end-to-end research report publication in `apps/api`:

- **Quant (`src/sentra_api/quant/`)**: Computes deterministic `Decimal` percentage revenue growth (`pct_growth_v1`) over comparable eligible periods with consistent units and scope, explicitly handling single-period, duration-mismatch, or zero-denominator cases as `unavailable`.
- **Council & Provider Adapter (`src/sentra_api/council/`, `src/sentra_api/storage/phase5_repo.py`)**: Orchestrates `bull`, `bear`, `skeptic`, and `judge` over Lens's immutable eligible bundle and deterministic growth receipt with strict `call_budget`, `timeout_seconds`, `max_tokens`, and at most 1 Judge revision when Verifier rejects a proposed claim. Separates `DeterministicFixtureProvider` (`execution_mode: "fixture_only"`) from `OpenAICompatibleProvider` (`execution_mode: "authorized_live"`), enforces `model_processing == "allowed"` before outbound calls, strips `<think>` private reasoning, and excludes credentials from traces/DB.
- **Checkpoints, Ordered Events & Atomic Report Publishing (`/api/research/*`)**: Persists `council_runs`, `council_outputs`, ordered `run_events` (`sequence` with `?after_sequence=` reconnect support), and `research_reports` (`UNIQUE(run_id)`). Supports `stop_after_stage` checkpoints and `POST /api/research/runs/{run_id}/resume` publishing exactly one report version (`v1`). Insufficient evidence (`422`) and unavailable/unconfigured model providers (`503` / `403`) fail without claiming success or publishing reports.

| Verification | Observed result |
| --- | --- |
| `apps/api/.venv/bin/ruff check --config apps/api/pyproject.toml apps/api/src apps/api/tests` | Passed (`All checks passed!`). |
| `apps/api/.venv/bin/mypy --config-file apps/api/pyproject.toml apps/api/src apps/api/tests` | Passed (`Success: no issues found in 55 source files`). |
| `apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests -v` | 19 passed, adding Phase 5 tests for end-to-end fixture-only Council report generation + idempotency, stop-after-`bull` checkpoint & resume publishing exactly 1 report, insufficient-evidence (`422`) and unconfigured-model (`503`) failure paths, mocked live HTTP model revision loop + `model_processing` permission gate + `<think>`/API-key isolation, HTTP 503 failure, and failure after max 1 revision. |

## Phase 6 — December 9, 2026

Extended `apps/api` with dated price storage, extended Quant numerical receipts, walk-forward calibrated Forecasting, and Paper Portfolio Risk simulations (adding and locking `numpy==2.5.5` in `uv.lock`):

- **Price ingestion & extended Quant (`src/sentra_api/storage/phase6_repo.py`, `src/sentra_api/quant/service.py`)**: Added SQLite `price_observations` with provenance and cutoff filtering (`POST /api/prices/import`, `GET /api/prices`). Extended `POST /api/quant/receipts` to `gross_margin_v1`, `operating_margin_v1`, `net_margin_v1`, `simple_return_v1`, `annualized_volatility_v1` (NumPy sample std `ddof=1`), and `max_drawdown_v1` (`Decimal`), surfacing zero denominators, missing price gaps, and inconsistent period durations explicitly as `unavailable`.
- **Walk-Forward Forecasting (`src/sentra_api/forecast/service.py`, `POST /api/forecast/evaluate`)**: Pre-defines `ForecastEventSpec` (`event_id`, `horizon_steps`, `threshold_return`, sample thresholds, `abstention_margin`), builds point-in-time trailing features and resolved labels, runs expanding chronological folds with 2x `horizon_steps` purge gaps keeping overlapping outcome windows out of training and calibration, calibrates L2-regularized IRLS logistic regression with disjoint Platt scaling, compares against a historical-frequency baseline, and reports held-out Brier score, coverage, sample size, abstentions, and calibration bins (abstaining cleanly when history is insufficient).
- **Paper Risk Simulator (`src/sentra_api/risk/service.py`, `POST /api/risk/simulate`)**: Evaluates paper holdings against `max_single_position_pct`, `max_sector_exposure_pct`, `max_gross_exposure_pct`, `min_cash_buffer_pct`, and optional `max_holding_volatility_pct`, and computes deterministic `Decimal` stress scenario P&L labelled `PAPER SIMULATION` while rejecting zero capital denominators (`422`).

| Verification | Observed result |
| --- | --- |
| `uv --directory apps/api add "numpy>=2.1.0,<3.0.0"` | Resolved 43 packages and locked/installed `numpy==2.5.5` in `apps/api/uv.lock`. |
| `apps/api/.venv/bin/ruff check --config apps/api/pyproject.toml apps/api/src apps/api/tests` | Passed (`All checks passed!`). |
| `apps/api/.venv/bin/mypy --config-file apps/api/pyproject.toml apps/api/src apps/api/tests` | Passed (`Success: no issues found in 63 source files`). |
| `apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests -v` | 22 passed, adding hand-worked Phase 6 tests for growth/margins/returns/volatility/drawdown, zero denominators, missing price gaps, inconsistent period durations, insufficient-history abstention, chronological purge-gapped folds with disjoint Platt calibration, abstention margin coverage trade-offs, paper position/sector/volatility limit violations, reproducible stress P&L, and zero-capital rejection. |

## Phase 7 — December 10, 2026

Implemented **Vault and ShockLab** across `apps/api` and `apps/web/app/shocklab`:

- **Vault snapshots & idempotent shock submissions (`src/sentra_api/vault/service.py`, `src/sentra_api/contracts/phase7.py`, `src/sentra_api/api/routes/vault.py`, `src/sentra_api/storage/sqlite.py`)**: Persists `shock_events` (with `UNIQUE(report_id, idempotency_key)` conflict checks) and immutable `vault_revisions` (`version > 1`) inside `write_transaction()`, evaluates document and note submissions through Atlas and Shield (including full-HTML prompt-injection screening via `ShieldService._html_flags` and `hypothetical_assumption` tier handling), enforces independent eligible primary-source corroboration for genuine corrections, records `rerun_scope` (`affected_dependants` vs `full_rerun_required`), and adds directed `SUPERSEDES` edges (`Phase4Repository.add_supersedes_edge`) in the Evidence Graph alongside recomputed `pct_growth_v1` receipts and Verifier decisions.
- **ShockLab UI & seed (`apps/web/app/shocklab/`, `apps/api/examples/seed_shocklab.py`, `apps/web/integration/shocklab.spec.ts`)**: Added report selection, imported-document / unverified-note / hypothetical-scenario submissions with persistent idempotency keys, version-to-version operand/growth comparisons (`v1` -> `v2`), `PAPER SIMULATION` results, and audit records.

| Verification | Observed result |
| --- | --- |
| `apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests/test_shocklab.py -v` | 10 passed covering concurrent idempotent replay + restart reload, `409` stale parent/conflict handling, `SUPERSEDES` graph edge and `/api/graph/affected` lineage, uncorroborated rumour and instruction-injection quarantine, `PAPER SIMULATION` scenario separation, late-source hold, instruction-bearing HTML filing quarantine, independent-source corroboration cases, and `full_rerun_required` recording on multi-claim parents. |

## Phase 8 — December 10, 2026

Connected the Next.js workspace (`apps/web`) to the typed FastAPI backend (`apps/api`) with persisted SSE streaming, `Last-Event-ID` reconnect, data vintage/provider error surfacing, and full-stack browser verification:

- **Persisted SSE streaming & deterministic ordering (`src/sentra_api/api/routes/research.py`, `src/sentra_api/council/service.py`, `src/sentra_api/lens/service.py`)**: Added `async_execution` support to `POST /api/research/runs` and `POST /api/research/runs/{run_id}/resume` (`202 Accepted`), added `GET /api/research/runs/{run_id}/events` (`text/event-stream`) replaying persisted `run_events` after `Last-Event-ID` / `after_sequence` and emitting `run_complete`, and sorted `LensService.retrieve_bundle` facts by `(period_end, doc published/version)` so later document versions deterministically supersede older ones.
- **Full-stack Next.js routes & shared shell (`apps/web/app/api/backend/[...path]/route.ts`, `apps/web/lib/sentra-api.ts`, `apps/web/lib/sse-client.ts`, `apps/web/components/workspace-shell.tsx`)**: Added an unbuffered SSE/JSON proxy route, typed backend contracts, `consumeRunEventsStream` with `Last-Event-ID` reconnect, and shared `WorkspaceShell` navigation/theme/command launcher across Research Desk (`/`), AI Council (`/council`), Evidence & Graph (`/evidence`), Forecast (`/forecast`), Risk Lab (`/risk`), and ShockLab (`/shocklab`). Research Desk preserves automatic fallback to the Phase 2 synthetic fixture provider when the FastAPI backend is offline and surfaces `/api/sources/status` provider errors and document vintage when connected.
- **Screens still using fixtures or deferred**: Research Desk offline fallback and `fixture_only` Council mode use synthetic `DEMO DATA` until live LLM credentials (`SENTRA_MODEL_BASE_URL`, `SENTRA_MODEL_API_KEY`) are provided; `/forecast` and `/risk` support importing labelled `DEMO DATA` synthetic prices (`Load synthetic prices`) until a licensed price feed is configured; **Overview**, **Company Workspace**, full **Intelligence Feed**, **SentraBench** (Phase 10), and persistent backend **Settings** remain deferred.

| Verification | Observed result |
| --- | --- |
| `apps/api/.venv/bin/ruff check --config apps/api/pyproject.toml apps/api/src apps/api/tests` | Passed (`All checks passed!`). |
| `apps/api/.venv/bin/mypy --config-file apps/api/pyproject.toml apps/api/src apps/api/tests` | Passed (`Success: no issues found in 69 source files`). |
| `apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests -v` | 35 passed in 1.80s (including `tests/test_phase8_sse.py` for SSE replay, `Last-Event-ID` reconnect, paused checkpoint async resume, and version ordering). |
| `cd apps/web && npm run lint && npm run typecheck && npx next build --webpack && npm run test:e2e` | ESLint, `next typegen && tsc --noEmit`, production webpack build (used instead of default Turbopack because this sandbox blocks child-process loopback TCP `connect EPERM 127.0.0.1`), and all 6 offline Phase 2 Playwright `test:e2e` tests passed (desktop + phone). |
| Seeded `uvicorn` (`apps/api/examples/seed_shocklab.py`) + `cd apps/web && npm run test:shocklab` | 4 passed (5.2s) across desktop (`1440×900`) and phone (`390×844`): `shocklab.spec.ts` plus `integration/fullstack.spec.ts` covering data vintage & unconfigured provider status, company/cutoff selection, SSE report creation with simulated mid-stream drop + `Last-Event-ID: 2` reconnect to durable report, live citation inspection, `/council` arguments + `live_required` `503` alert, `/evidence` facts/Shield/graph/providers, `/forecast` synthetic price import & calibration bins, `/risk` `PAPER SIMULATION` stress & violations, ShockLab v1 -> v2 comparison, zero horizontal overflow, and zero Axe violations across every page. |

## Phase 9 — December 10, 2026

Reviewed all six running full-stack screens at 1440×900, 1280×800, 768×1024 and 390×844 with Playwright Chromium. Fixed compressed evidence, graph and provider tables by keeping readable columns inside keyboard-scrollable regions. Fixed toolbar overflow at 320 CSS px. Captured before/after screenshots and the issue log in [UI_AUDIT.md](UI_AUDIT.md).

Backend Ruff and mypy passed, 35 Pytest tests passed, frontend lint, type checking and production build passed, 6 Research Desk browser tests and 4 full-stack and ShockLab browser tests passed. The 24 route/viewport axe scans reported zero violations. Native browser zoom and assistive technology sessions remain unverified. The named Impeccable and Vercel design skills were unavailable here.

## Phase 10 — December 10, 2026

Added SentraBench as a reproducible synthetic evaluation runner, a committed measured JSON report, `GET /api/evaluation/sentrabench` and the `/bench` workspace page. The suite exercises 17 labelled decisions through FastAPI's normal routes, including exact page 14/table 2/FY26 locator matching, calculation rejection, missing-evidence abstention, cross-entity and cutoff rejection, rumour and instruction quarantine, valid negative disclosure acceptance, retrieval isolation, report publication, correction, idempotent replay and paper scenario.

The recorded local sample passed 17/17 cases with 1/1 expected abstention. The sum of measured case latencies was 194.677 ms. Council made 4 deterministic fixture calls and 0 external model calls, so measured external model charges were $0.00. These figures describe a controlled synthetic INR-crore corpus, not real Indian-filing performance. [SUBMISSION.md](SUBMISSION.md) records the requirement matrix, demo sequence, data limitations and steps requiring the official handbook.

| Verification | Observed result |
| --- | --- |
| `PYTHONPATH=apps/api/src apps/api/.venv/bin/python -m sentra_api.evaluation.sentrabench --output apps/api/src/sentra_api/evaluation/reports/synthetic-v1.json` | 17/17 passed, runner exit 0. |
| Backend Ruff and strict mypy | Passed, 74 source files type-checked. |
| `apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests -q` | 36 passed, 1 Starlette/httpx deprecation warning. |
| `cd apps/web && npm run lint && npm run typecheck && npm run build` | Passed. Production build includes `/bench`. |
| `cd apps/web && npm run test:e2e` | 6 passed. |
| Seeded API with `cd apps/web && SENTRA_API_ORIGIN=http://127.0.0.1:8187 npm run test:shocklab` | 4 passed, including the SentraBench page in the full-stack desktop and phone journey. |
| `uv build apps/api --out-dir /tmp/sentra-phase10-dist` | Source distribution and wheel built. The wheel contains the runner and measured JSON artifact. |
| Chromium screenshot and axe pass on `/bench` | 17 rows shown, zero axe violations and no page overflow at 1440, 390 or 320 CSS pixels. |

## Post Phase 10 — Genuine RBI source probe — December 10, 2026

Exercised a genuine [RBI Monetary Policy Committee publication](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=63287) through the normal remote Atlas import, Shield decision and Lens retrieval routes. The first attempt failed with HTTP 422 because the RBI page uses one-column layout tables, which Atlas treated as malformed financial statements. Atlas now skips unmarked tables for `official_macro` HTML and indexes the narrative paragraphs. Explicitly marked `data-table` tables continue through strict numeric validation. Added a mocked remote-import regression that checks the accepted narrative, the absence of fabricated facts, the pre-observation replay exclusion and rejection of a malformed marked table.

The final local probe passed: Shield marked the document `eligible`, Lens returned a passage containing the policy repo rate, and replay before observation returned zero eligible sources. The observed version had SHA-256 `84eb48882cf0de585f701fb35d8017a1bf8d70f559b9faf5c99d2cd7ead93402`, 22 passages and 0 parsed financial-table facts; the probe completed in 2690.219 ms. RBI source bytes lived only in a temporary database and were deleted on exit. The RBI page provides a publication day without a precise time, so the manifest uses a conservative end-of-day IST timestamp. Earlier fetches had different raw HTML hashes, so page-byte hashes should be interpreted per observed version. This is one source smoke test, not a real-corpus accuracy estimate or proof of model-processing rights.

| Verification | Observed result |
| --- | --- |
| `PYTHONPATH=apps/api/src apps/api/.venv/bin/python -m sentra_api.evaluation.rbi_probe` | Passed after parser fix; Shield eligible, one matching passage ID, pre-observation replay sources 0. |
| `apps/api/.venv/bin/ruff check --config apps/api/pyproject.toml apps/api/src apps/api/tests` | Passed. |
| `apps/api/.venv/bin/mypy --config-file apps/api/pyproject.toml apps/api/src apps/api/tests` | Passed; 74 source files. |
| `apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests -q` | 37 passed; one existing Starlette/httpx deprecation warning. |
| `uv build apps/api --out-dir /tmp/sentra-rbi-probe-dist` | Source distribution and wheel built; the wheel contains `sentra_api/evaluation/rbi_probe.py`. |

The RBI probe does not yet support extraction of the publication's structured tables or numerical claim verification. Company filing, permitted market/news feeds, live model evaluation and public deployment remain outstanding.

## Post Phase 10 — Indian corporate disclosure research — December 10, 2026

[INDIAN_DISCLOSURE_RESEARCH.md](INDIAN_DISCLOSURE_RESEARCH.md) records primary-source comparisons of SEBI's filing directory, NSE's integrated-filing/XBRL route and data policy, TCS's FY2026 annual statements and site terms, and Infosys's blocked PDF access and terms. The concrete test was a local, in-memory fetch of TCS's one-page consolidated statement. Its first Atlas parse silently omitted FY2026 revenue because pdfplumber put that number on an unlabelled continuation row. Added a PDF-row repair that requires agreement with a full PDF text line and a synthetic positive/negative regression. A second local probe through `/api/imports/multipart` produced both hand-checked revenue values (₹267,021 crore FY2026 and ₹255,324 crore FY2025), 68 candidate facts and one passage. Shield quarantined the document because the exact split-PDF publication time remains unproven. Raw TCS bytes were not committed or sent to a model provider.

| Verification | Observed result |
| --- | --- |
| In-memory `httpx` + `pdfplumber` probe of the [TCS consolidated statement](https://www.ar.tcs.com/files/splits/consolidated-statement-of-profit-and-loss.pdf) | HTTP 200; 186,929 bytes; one page; one table; 50 extracted rows. Before repair, only FY2025 revenue was present in Atlas candidate facts. |
| Temporary `TestClient` POST `/api/imports/multipart` with two hand-checked expectations | HTTP 201; 68 candidates; 2 matched hand-checked revenue facts; Shield `quarantined` due unknown publication time. Temporary bytes/database deleted. |
| Backend Ruff and strict mypy | Passed; 74 source files checked by mypy. |
| `apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests -q` | 38 passed after the test-label correction; one existing Starlette/httpx deprecation warning. |
| `uv build apps/api --out-dir /tmp/sentra-indian-disclosure-dist` | Source distribution and wheel built successfully. |

The fact-level publication gate and row-level unit typing remain open. Parsed earnings-per-share and share-count cells must not inherit ₹-crore units or become publishable merely because the document has a date. The TCS company page lists the annual report on 15 May 2026, but this probe did not establish that the later split-PDF bytes were identical to that version.

## Post Phase 10 — Fact publication and unit gate — December 10, 2026

Added one backend policy for extracted financial facts: Lens excludes unchecked external cells from research bundles, while Verifier rejects direct citations to them and numeric corporate claims supported only by passages. The Evidence Explorer continues to show candidate cells with an explicit “Source cell checked” or “Unreviewed candidate” label. Project-authored synthetic data remains available in clearly labelled demo mode. External hand-check expectations now require an expected currency, unit scale, page, table, row and column; a mismatch rejects the import. Atlas distinguishes explicit per-share, share-count, percentage and times rows from a table's monetary unit.

A second local TCS PDF probe used the time of fetching the exact bytes as a conservative first-seen availability bound. Through `/api/imports/multipart`, Atlas produced 68 candidates (64 ₹-crore, two per-share, two share-count), of which two revenue cells passed value, locator and unit expectations. Shield marked this first-seen version eligible for a current replay. Lens returned only the two checked revenue cells, and Verifier rejected an unchecked earnings-per-share claim cited by fact ID. The original publication date of those exact bytes, public display rights and model-processing rights remain unproven. The probe retained no PDF bytes after exit.

| Verification | Observed result |
| --- | --- |
| `apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests -q` | 39 passed, including the new normal-route candidate/checked/unchecked/wrong-unit/passage-bypass case; one existing Starlette/httpx deprecation warning. |
| Backend Ruff and strict mypy | Passed; 76 source files type-checked. |
| `PYTHONPATH=apps/api/src apps/api/.venv/bin/python -m sentra_api.evaluation.sentrabench --output /tmp/sentra-fact-gate-sentrabench.json` | 17/17 synthetic cases passed, one expected abstention. This rerun did not overwrite the committed report. |
| `cd apps/web && npm run lint && npm run typecheck && npm run build` | Passed. |
| `cd apps/web && npm run test:e2e` | 6 passed. |
| Seeded local API with `cd apps/web && SENTRA_API_ORIGIN=http://127.0.0.1:8187 npm run test:shocklab` | 4 passed across desktop and phone. |
| `uv build apps/api --out-dir /tmp/sentra-fact-gate-dist` | Source distribution and wheel built successfully. |

Fact-level policy currently treats `is_hand_checked` as the evidence review signal. Checking all candidate units and independent structured-source corroboration remain future work. Source-level Shield eligibility and point-in-time availability still apply separately.

## Post Phase 10 — Deployment readiness, candidate fact review, Overview & design skill — December 10, 2026

- **Deployment & backend-origin diagnostics (`src/sentra_api/demo_seed.py`, `src/sentra_api/api/app.py`, `src/sentra_api/config.py`, `apps/api/Dockerfile`, `apps/web/Dockerfile`, `render.yaml`, `compose.yaml`)**: Added `SENTRA_AUTO_SEED_DEMO`, `SENTRA_AUTO_SEED_PRICES`, and `SENTRA_CORS_ORIGINS` settings with an idempotent FastAPI lifespan seed helper (`seed_demo_workspace`), stateful container packaging for `apps/api` and `apps/web`, and explicit `backendOfflineMessage()` diagnostics in `apps/web` when `SENTRA_API_ORIGIN` is unset on Vercel/production hosts.
- **Candidate fact review & Shield audit UI (`POST /api/evidence/{fact_id}/review`, `GET /api/evidence/reviews`, `apps/web/app/evidence/evidence-client.tsx`)**: Persists unit-checked candidate fact audits in SQLite `fact_reviews`, promotes/demotes `financial_facts.is_hand_checked` with `422` protection against unit mismatches, and exposes both candidate cell auditing and Shield decision reviews in `/evidence`.
- **Workspace Overview, reading modes & design skill (`apps/web/app/overview/page.tsx`, `apps/web/components/report.tsx`, `.agents/skills/sentra-design-system/`)**: Added `/overview` (recent runs, pending Shield quarantines, audited candidate count, source availability), added `Standard` / `Plain language` / `Detailed IDs` reading modes on Research Desk preserving numeric figures and citations, and packaged [DESIGN.md](DESIGN.md) as a static repository skill at `.agents/skills/sentra-design-system/`.

| Verification | Observed result |
| --- | --- |
| `apps/api/.venv/bin/ruff check --config apps/api/pyproject.toml apps/api/src apps/api/tests apps/api/examples` | Passed (`All checks passed!`). |
| `apps/api/.venv/bin/mypy --config-file apps/api/pyproject.toml apps/api/src apps/api/tests apps/api/examples` | Passed (`Success: no issues found in 79 source files`). |
| `apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests -v` | 40 passed (`2.33s`), adding `tests/test_demo_bootstrap.py` and unit-validated `POST /api/evidence/{fact_id}/review` + `GET /api/evidence/reviews` audit assertions in `tests/test_fact_publication_gate.py`. |
| `cd apps/web && npm run lint && npm run typecheck && npx next build --webpack && npm run test:e2e` | Passed; built all 9 routes (including `/overview`) and passed all 6 Phase 2 `test:e2e` browser tests (`3.7s`). |
| Seeded `uvicorn` + `cd apps/web && npm run test:shocklab` | 4 passed (`6.9s`) across desktop (`1440×900`) and phone (`390×844`), covering `/overview`, reading mode toggles, `/evidence` cell audit drawer, `/bench`, SSE reconnect, and ShockLab `v1` -> `v2` comparison with zero Axe violations and zero horizontal overflow. |
| `uv build apps/api --out-dir /tmp/sentra-phase11-dist` | Source distribution and wheel built cleanly. |

Note: Local Docker daemon was not running in this environment (`Cannot connect to the Docker daemon`), so container images from `Dockerfile` / `compose.yaml` were not executed locally, and live cloud deployment (`SENTRA_API_ORIGIN` on Vercel) requires deploying `apps/api` to a stateful host such as Render and setting `SENTRA_API_ORIGIN` in Vercel.

## 2026-12-10 — Company Workspace, Intelligence Feed & Quarantine, Settings, Tamil fallback, and unit hardening

Completed the remaining locally implementable workspace screens, feed aggregation API, Tamil explanation fallback, and unit/unknown-fact guards:

- Added `GET /api/feed` (`company_id`, `kind`, `quarantined_only`, `limit`) in `apps/api/src/sentra_api/api/routes/feed.py` and `list_intelligence_feed` in `storage/sqlite.py` (backed by new `FeedItem` / `FeedResponse` contracts in `contracts/api.py`) aggregating `import`, `shield`, `shock`, `run`, and `fact_review` events in reverse chronological order.
- Added `/companies` and `/companies/[companyId]` (`apps/web/app/companies/`), `/feed` and `/feed?quarantinedOnly=true` (`apps/web/app/feed/page.tsx`), and `/settings` (`apps/web/app/settings/`) to `apps/web`, added `/companies`, `/feed`, and `/settings` links to `WorkspaceShell` (`apps/web/components/workspace-shell.tsx`), synced TypeScript types in `apps/web/lib/sentra-api.ts`, and added a `Re-run Council` link on ShockLab `full_rerun_required` events (`apps/web/app/shocklab/page.tsx`).
- Added a Tamil explanation mode toggle (`தமிழ்` / English fallback disclosure) and synced `localStorage` preferences (`sentra-theme`, `sentra-reading-mode`, `sentra-language`) across Settings and `ResearchDesk` (`apps/web/components/report.tsx`, `apps/web/components/research-desk.tsx`) without changing numbers, qualifiers, versions, or citations.
- Hardened `_detect_row_unit` in `apps/api/src/sentra_api/atlas/parsers.py` for `ratio` / `multiple` (`NONE`, `times`, `×`) and row-level `in lakhs` / `in crores` scale overrides, rejected `UNKNOWN` currency or `unknown` `unit_scale` in `shield/fact_policy.py` and `verifier/service.py`, and added regression tests in `apps/api/tests/test_feed_and_company.py`.
- Updated `README.md` to reflect `/companies`, `/feed`, `/settings`, and remaining external dependencies (`SENTRA_SEC_USER_AGENT`, `SENTRA_MODEL_*`, licensed market prices, remote hosting).

| Verification | Observed result |
| --- | --- |
| `cd apps/api && .venv/bin/ruff check --fix . && .venv/bin/ruff check .` | Passed (`All checks passed!` after fixing 10 existing `I001` import-order warnings in `apps/api/tests/*.py`). |
| `cd apps/api && .venv/bin/mypy src tests` | Passed (`Success: no issues found in 80 source files`). |
| `cd apps/api && .venv/bin/pytest -v` | 41 passed, 1 warning (`StarletteDeprecationWarning`) in `2.39s`, covering new `tests/test_feed_and_company.py`. |
| `cd apps/api && PYTHONPATH=src .venv/bin/python -m sentra_api.evaluation.sentrabench --output /tmp/sentra-phase12-sentrabench.json` | Passed (`17/17` cases, `0` failed, `latency_ms_total: 174.663`, `external_model_calls: 0`). |
| `cd apps/api && uv build --out-dir /tmp/sentra-phase12-dist` | Built `sentra_api-0.1.0-py3-none-any.whl` (115K) and `sentra_api-0.1.0.tar.gz` (141K). |
| `cd apps/web && npm run lint && npm run typecheck && npx next build --webpack && npm run test:e2e` | Passed; compiled all 12 page routes plus `/api/backend/[...path]` and passed all 6 Phase 2 offline Playwright tests (`3.7s`). |
| Seeded `uvicorn` (`SENTRA_AUTO_SEED_DEMO=true`, `SENTRA_AUTO_SEED_PRICES=true`) + `cd apps/web && npm run test:shocklab` | 4 passed (`8.8s`) across desktop (`1440×900`) and phone (`390×844`), covering Tamil fallback toggle, `/companies`, `/companies/company-a-synthetic`, `/feed`, `/feed?quarantinedOnly=true`, `/settings`, `/overview`, reading modes, `/evidence`, `/council`, `/forecast`, `/risk`, `/shocklab`, and `/bench` with zero Axe violations and zero horizontal overflow. |

## Post Phase 12 — Shared API access token — December 10, 2026

Added optional instance-level bearer authentication for remote API deployments:

- `SENTRA_API_ACCESS_TOKEN` is stored as a Pydantic `SecretStr`, requires 32 or more non-whitespace characters when set, and gates every `/api/*` request with a constant-time credential comparison. Invalid or missing credentials receive `401`; CORS preflight and public `/health` remain available for browser preflight and container health checks.
- The Next.js backend proxy, server-rendered API helper (`lib/sentra-api-server.ts`, marked `server-only`), and ShockLab server API helper attach `SENTRA_BACKEND_ACCESS_TOKEN` server-side. The Render blueprint generates the API token, and README instructions require copying the value to the web host. Compose passes one local environment value to both services.
- This is one shared installation credential, not per-user authentication or row-level access control. An unset token preserves local development and leaves the API open, so remote hosts must configure it.

| Verification | Observed result |
| --- | --- |
| `apps/api/.venv/bin/ruff check --fix --config apps/api/pyproject.toml apps/api/src apps/api/tests` then full Ruff check | Fixed 11 import-order warnings (including the new test); all checks passed. |
| `apps/api/.venv/bin/mypy --config-file apps/api/pyproject.toml apps/api/src apps/api/tests` | Passed with strict mode, 82 source files. |
| `apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests -v` | 44 passed, including required/invalid token, public health, CORS preflight/error headers, and token strength checks. |
| `cd apps/web && npm run lint` and `cd apps/web && npm run typecheck` | Both passed. |
| `cd apps/web && npx next build --webpack` | Passed and generated all 13 workspace/API routes. The default Turbopack build stalled at “Creating an optimized production build” in this environment and was stopped; the webpack build completed. |
| `SENTRA_API_ORIGIN=http://127.0.0.1:8187 SENTRA_BACKEND_ACCESS_TOKEN=<temporary-test-token> ./node_modules/.bin/playwright test --config playwright.shocklab.config.ts integration/api-auth.spec.ts` | 6 passed across desktop and phone, covering the Next.js proxy, server-rendered Company Workspace, and ShockLab server fetch path. API requests without the token were rejected with `401`; browser requests through configured server paths succeeded. |

## Post Phase 12 — Deep audit fixes, Research Vault, and Quarantine inspection — December 10, 2026

Audited the backend (`apps/api`) and frontend (`apps/web`) against `UX_FLOWS.md`, `DESIGN.md`, `COMPONENTS.md`, `ARCHITECTURE.md`, and `SECURITY.md`, resolving identified bugs and completing missing UI workflows:

- **Backend & Storage (`apps/api`)**:
  - Fixed wheel-mode `_default_data_dir()` fallback and converted `model_api_key` to `SecretStr` (`config.py`); wrote raw source blobs via unique `.tmp` files with `0o400` permissions (`blob_store.py`); hardened SSRF host/credential/DNS/streaming size checks (`providers.py`) and SEC CIK/exhibit validation (`sec_edgar.py`); configured SQLite `busy_timeout = 10000`, atomic `write_transaction()`, `company_id`-scoped `document_versions` numbering + `UNIQUE(company_id, document_id, version_number)`, unit-checked fact review validation blocking `UNKNOWN` unit confirmation, and atomic `claim_paused_run_for_resume`.
  - Fixed `_ENDED_MARCH_RE` quarter/half-year duration inference, word-boundary currency detection, `%` row exclusion, finite `Decimal` parenthetical negative parsing, safe spans, and duplicate `cell_id` disambiguation (`parsers.py`); extended Shield screening to HTML comments and JSON `financial_facts` fields (`shield/service.py`) plus temporal & origin corroboration checks (`corr.published_at <= doc.published_at`); fixed Quant latest-version margin/growth selection and Verifier statement number extraction (stripping dates/`FY2025-26`), normalized entity matching, unredacted passage entailment (`redact=False`), `profitability_assessment` fact/passage gating, `pct_growth_v1` period check, and `DERIVED_FROM` graph edges (`fact->doc`, `passage->doc`).
  - Added Vault and Feed inspection endpoints (`GET /api/vault/reports`, `GET /api/vault/reports/{report_id}/compare`, `GET /api/vault/reports/{report_id}/events/{event_id}`), `q=` text filter on `GET /api/evidence`, `from_date`/`to_date`/unified quarantine dispositions and pre-limit `total` on `GET /api/feed`, `shield_decisions`/`last_snapshot_at` on `GET /api/companies/{company_id}`, Council `as_of` error handling and failed-run recording, Forecast positive lookback & synthetic-flag fixes, Risk duplicate-holding weight aggregation, container `/health` healthcheck (`Dockerfile` / `compose.yaml`), and `tests/test_bugfix_regressions.py`.
- **Frontend Workspace (`apps/web`)**:
  - Fixed `/api/backend/[...path]` `SEGMENT_RE` so colon-containing `fact_id` paths (`doc:fact:1`) work cleanly, along with `arrayBuffer()` forwarding and hop-by-hop header cleanup; fixed empty `?as_of=` serialization on `/forecast` and `/risk`; extended `extractApiErrorMessage`, SSE `stream_timeout` seamless resume and 4xx fast-fail, `keepTabInDialog` focus trapping across `a[href]`, anti-FOUC inline theme initialization, and mobile (`<= 440px`) toolbar spacing preserving `.mobile-shocklab-link`.
  - Added **Research Vault** (`/vault`) version diff and calculation receipt table; added the interactive Quarantine detail review panel (`/feed?quarantinedOnly=true&event=...`) and feed date filters; expanded `/evidence` with search filter (`q=`), expandable source passages, and `DERIVED_FROM` impact traversal; expanded `/forecast` (`quant.margins` + inline SVG calibration reliability plot) and `/risk` (multi-holding rows + sector exposure breakdown); synced Report Tamil scope translation, Plain-language unit expansion, conditional open questions, and real mode/error surfacing across `/overview`, `/bench`, `/settings`, `/companies/[companyId]`, and `/council`.

| Verification | Observed result |
| --- | --- |
| `cd apps/api && .venv/bin/ruff check . && .venv/bin/mypy src tests` | Passed (`All checks passed!`, `Success: no issues found in 83 source files`). |
| `cd apps/api && .venv/bin/pytest -v` | 48 passed, 1 warning (`StarletteDeprecationWarning`) in `2.49s` (including `tests/test_bugfix_regressions.py`). |
| `cd apps/api && PYTHONPATH=src .venv/bin/python -m sentra_api.evaluation.sentrabench --output /tmp/sentra-final-sentrabench.json` | Passed (`17/17` cases, `0` failed, `latency_ms_total: 172.327`, `external_model_calls: 0`, output cleaned). |
| `cd apps/api && uv build --out-dir /tmp/sentra-final-dist` | Built `sentra_api-0.1.0-py3-none-any.whl` and `sentra_api-0.1.0.tar.gz` cleanly (output cleaned). |
| `cd apps/web && npm run lint && npm run typecheck && npx next build --webpack` | Passed (`eslint`, `tsc --noEmit`, compiled all 14 routes including `/vault` and `/api/backend/[...path]`). |
| `cd apps/web && npm run test:e2e` (FastAPI offline) | 6 passed (`3.5s`) across desktop (`1440×900`) and phone (`390×844`). |
| Seeded `uvicorn` (`SENTRA_AUTO_SEED_DEMO=true`, `SENTRA_AUTO_SEED_PRICES=true`) + `cd apps/web && npm run test:shocklab` | 10 passed (`10.9s`) across desktop (`1440×900`) and phone (`390×844`), including ShockLab reload/quarantine checks, `fullstack.spec.ts` (colon-id cell audit submission, Feed Quarantine review, Vault `v1` vs `v2` diff), and zero Axe violations or horizontal overflow. |
| Auth-enabled `uvicorn` (`SENTRA_API_ACCESS_TOKEN` set) + direct `curl /api/companies` + `SENTRA_BACKEND_ACCESS_TOKEN=... playwright test --config playwright.shocklab.config.ts integration/api-auth.spec.ts` | Unauthenticated direct API request returned `401`; 6 passed (`1.3s`) across desktop and phone via proxy, SSR, and ShockLab server actions. |

### Submission media & deployment blueprint update — December 10, 2026

- Recorded full-environment narrated walkthrough video (`docs/demo/sentra-demo.mp4`, 115.72s, 1440×810 H.264 + 48 kHz AAC stereo voiceover, `5103237` bytes / ~4.87 MiB) synced against FastAPI + Next.js with `SENTRA_API_ACCESS_TOKEN`, `SENTRA_BACKEND_ACCESS_TOKEN`, `SENTRA_CORS_ORIGINS`, `SENTRA_AUTO_SEED_DEMO=true`, and `SENTRA_AUTO_SEED_PRICES=true`, plus 12 updated `1440×810` screenshots under `docs/screenshots/submission/`.
- Fixed `demo_seed.py` (`_synthetic_price_observations` import) so seeded demo prices set explicit `published_at` / `observed_at` (`2026-05-21` IST) instead of runtime `now`, enabling initial `/forecast` and `/risk` loads at `as_of=2026-05-21` to evaluate all 68 observations immediately (verified via updated `test_demo_bootstrap.py`: `.venv/bin/ruff check .`, `.venv/bin/mypy src tests` on 83 files, `.venv/bin/pytest -q` — `48 passed, 1 warning in 2.28s`).
- Added `scripts/run-local.sh` and updated `apps/api/.env.example` so full-stack local runs configure all required environment variables out of the box.
- Switched `render.yaml` default Blueprint compute from paid `plan: starter` + attached `disk` to `plan: free` with `SENTRA_DATA_DIR=/tmp/sentra-data` (and `SENTRA_CORS_ORIGINS=""`) so free-tier Blueprint deployment requires no billing card while seeding demo filings and prices on boot. Updated `apps/api/Dockerfile` `HEALTHCHECK` to follow `${PORT:-8000}` and pre-create writable `/var/data` and `/tmp/sentra-data`, and excluded `docs/demo` and `docs/screenshots` in `.dockerignore`.

## Remaining validation

- Obtain the official revised PromptWaves handbook to check submission fields and judging criteria.
- Public Devfolio pages rechecked on 10 December 2026 at 9:14 PM IST: the overview had only general event information and marked the hackathon live; the schedule page, set to Calcutta time, listed an end at 10:00 PM IST that day and results at 7:00 PM IST on 13 December; the Projects page showed zero submissions. No revised challenge handbook, judging weights, or required submission fields were exposed. See the updated [submission review](SUBMISSION.md). [Official event page](https://promptwaves.devfolio.co/), [official schedule](https://promptwaves.devfolio.co/schedule), [official projects page](https://promptwaves.devfolio.co/projects)
- Evaluate reviewed genuine Indian filings and permitted market/news data before making real-corpus accuracy or false-positive claims.
- Configure and measure a live model provider (`SENTRA_MODEL_*`), `SENTRA_SEC_USER_AGENT`, and authorized price feeds if included in final deployment.
- Verify Docker Compose (`compose.yaml`, Docker daemon unavailable locally) and the deployed production URL + `SENTRA_API_ORIGIN` / `SENTRA_BACKEND_ACCESS_TOKEN` wiring in a live browser.
