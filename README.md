# SENTRA

Sentra is a financial research workspace under development for Indian company disclosures. Its first runnable Research Desk uses synthetic financial statements. Select a company and as-of date, open its report and follow the revenue finding to the cited table cells and calculation.

## Start here

1. Follow one example through the nine engines in [Architecture](docs/ARCHITECTURE.md).
2. Read the [product requirements](docs/PRODUCT.md), [design brief](docs/DESIGN.md), [source registry](docs/DATA_SOURCES.md) and [security design](docs/SECURITY.md).
3. View the [Research Desk and ShockLab wireframes](docs/WIREFRAMES.md), [user journeys](docs/UX_FLOWS.md) and [component inventory](docs/COMPONENTS.md).
4. Use the [phase prompts](docs/CODEX_PLAYBOOK.md) one at a time. Check [implementation status](docs/PROGRESS.md) before starting a phase.

## Run the Research Desk

Use Node.js 22.13 or newer and npm. From the repository root, run:

```sh
cd apps/web
npm ci
npm run dev
```

Open the local URL printed by Next.js. The default report is Company A on 21 May 2026. Activate **View revenue growth evidence** to find the FY25 and FY26 cells, then expand **Cell references** for their identifiers and period ends. Close the inspector to return to the finding.

Try Company B on the same date for a missing citation, or 20 May for a cutoff before either report was observed. The application reads one local, typed fixture provider and displays **DEMO DATA**. It requires no API keys. [Fixture provider](apps/web/lib/fixture-provider.ts)

## Verify the frontend

Run these commands from `apps/web`. The browser suite starts its own production server on loopback port 4176 and saves screenshots under `test-results/`.

```sh
npm run lint
npm run typecheck
npm run build
npx playwright install chromium --only-shell
npm run test:e2e
```

Codex assisted with research, design, implementation and testing. The proposed Python backend, ingestion of permitted filings and model integrations belong to subsequent phases. The project scope is educational research and paper simulation.
