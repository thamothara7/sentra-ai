# Phase 9 interface audit

## Scope and method

On 10 December 2026, I inspected the running Next.js production build against a seeded local FastAPI instance using Playwright's bundled Chromium. The seed supplied project-authored synthetic filings and a published Council report. I reviewed Research Desk, AI Council, Evidence Explorer, Forecast Research, Risk Laboratory and Market Shock Lab at 1440×900, 1280×800, 768×1024 and 390×844. I also checked reflow at 320×720, corresponding to a narrow CSS viewport. The screen matrix ran with `prefers-reduced-motion: reduce`.

The audit checked each page's heading, visible controls, page width and automated axe results. The existing browser journeys exercised keyboard navigation, modal focus and focus restoration, report creation, evidence inspection, graph alternatives, scenario submission and persisted version comparison. The Phase 9 regression check focuses the evidence table and scrolls it with the Right Arrow key.

## Issue and resolution

| Screen | Before | Change | After |
| --- | --- | --- | --- |
| Evidence Explorer, graph and provider tables | On a 390 px phone, headings such as “Decision” and values such as document IDs wrapped into single-character columns. The same dense tables were hard to scan at 1440 px. | Set a readable minimum table width, kept overflow inside each labelled, keyboard-focusable table region and prevented heading words from breaking. | The phone shows readable first columns and the region scrolls horizontally by keyboard. The page stays 390 px wide. At 1440 px the fact header is 282 px wide and the table fits without internal scrolling. |
| Workspace toolbar at 320 CSS px | The quick ShockLab link extended the toolbar to 350 px and created page-level horizontal overflow. | Hide that quick link at 350 px and below. The workspace menu remains available. | All six audited routes measure 320 px of document width in a 320 px viewport. |

The screen review also checked the current report's source, period and values, Council's unresolved profitability question, Shield's decision and reason, and ShockLab's separate paper simulation label. The first browser journey displays both cited revenue cells and returns focus to the citation after closing its inspector. The full-stack journey confirms a quarantined submission keeps the factual version intact.

## Screenshots

Before and after evidence tables are captured at [390 px before](ui-audit/evidence-390.png), [390 px after](ui-audit/evidence-390-after.png), [1440 px before](ui-audit/evidence-1440.png) and [1440 px after](ui-audit/evidence-1440-after.png). The mobile after screenshot includes the visible keyboard focus outline. Baseline captures of the other screens are in [ui-audit](ui-audit), with desktop and phone variants for Research Desk, Council, Forecast, Risk and ShockLab.

## Verification

| Check | Observed result |
| --- | --- |
| Six routes at four specified viewports, 24 axe scans | Zero reported axe violations. All document widths matched their viewports. |
| Six routes at 320×720 | All document widths were 320 px after the toolbar change. |
| Evidence table at 390 px | Region measured 308 px wide with 900 px of table content. A Right Arrow key press moved its scroll position from 0 to 40 px. The document width stayed 390 px. |
| Reduced motion | Chromium reported a matching `prefers-reduced-motion: reduce` media query in the audit context. The application stylesheet disables transitions and animations under that query. |
| `apps/api/.venv/bin/ruff check --config apps/api/pyproject.toml apps/api/src apps/api/tests apps/api/examples` | Passed. |
| `apps/api/.venv/bin/mypy --config-file apps/api/pyproject.toml apps/api/src apps/api/tests apps/api/examples` | Passed on 70 files. |
| `apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests -q` | 35 passed with one Starlette/httpx deprecation warning. |
| `cd apps/web && npm run lint && npm run typecheck && npm run build` | Passed. Next.js built all eight routes. |
| `cd apps/web && npm run test:e2e` | 6 passed across desktop and phone. |
| `cd apps/web && SENTRA_API_ORIGIN=http://127.0.0.1:8186 npm run test:shocklab` | 4 passed across desktop and phone, including the mobile table keyboard regression. |

The playbook names Impeccable and Vercel design skills for this phase. They were unavailable in this environment. The review used the repository's design brief and rendered browser output. Automated axe checks cover only detectable issues. A formal user study, assistive technology session and native browser zoom session remain unverified.
