# SENTRA

Sentra is a financial research workspace under development for Indian company disclosures. Its first runnable Research Desk uses synthetic financial statements. Select a company and as-of date, open its report and follow the revenue finding to the cited table cells and calculation.

## Start here

1. Follow one example through the nine engines in [Architecture](docs/ARCHITECTURE.md).
2. Read the [product requirements](docs/PRODUCT.md), [design brief](docs/DESIGN.md), [source registry](docs/DATA_SOURCES.md) and [security design](docs/SECURITY.md).
3. View the [Research Desk and ShockLab wireframes](docs/WIREFRAMES.md), [user journeys](docs/UX_FLOWS.md), [component inventory](docs/COMPONENTS.md), [interface audit](docs/UI_AUDIT.md), [submission review](docs/SUBMISSION.md), [demo walkthrough video](docs/demo/sentra-demo.mp4), and [workspace screenshots](docs/screenshots/submission/).
4. Use the [phase prompts](docs/CODEX_PLAYBOOK.md) one at a time. Check [implementation status](docs/PROGRESS.md) before starting a phase.

## Run the Research Desk

Use Python 3.12 (`uv`), Node.js 22.13+, and npm. To start both the authenticated seeded backend and Next.js frontend together with all local environment variables (`SENTRA_DATA_DIR`, `SENTRA_AUTO_SEED_DEMO=true`, `SENTRA_AUTO_SEED_PRICES=true`, `SENTRA_API_ACCESS_TOKEN`, `SENTRA_BACKEND_ACCESS_TOKEN`, `SENTRA_CORS_ORIGINS`, `SENTRA_API_ORIGIN`), run from the repository root:

```sh
./scripts/run-local.sh
```

Or start the frontend alone from `apps/web`:

```sh
cd apps/web
npm ci
npm run dev
```

Open the local URL printed by Next.js. When the FastAPI backend (`SENTRA_API_ORIGIN`, default `http://127.0.0.1:8000`) is running, the workspace connects **Overview** (`/overview`), Research Desk (`/`), **Companies** (`/companies` and `/companies/[companyId]`), **AI Council** (`/council`), **Evidence & Graph** (`/evidence`), **Intelligence Feed** (`/feed`, `/feed?quarantinedOnly=true`, and Quarantine detail review `?event=...`), **Research Vault** (`/vault`), **Forecast** (`/forecast`), **Risk Lab** (`/risk`), **ShockLab** (`/shocklab`), **SentraBench** (`/bench`), and **Settings** (`/settings`) to the typed API via `/api/backend/*`, driving run progress from persisted SSE events (`/api/research/runs/{run_id}/events` with `Last-Event-ID` reconnect) and surfacing provider errors and data vintage.

When the backend is offline, Research Desk (`/`) falls back cleanly to the Phase 2 local fixture provider (`DEMO DATA`, Company A and Company B on `2026-05-21`). Activate **View revenue growth evidence** to inspect the FY25 and FY26 cells, then expand **Cell references** for their identifiers and period ends. Close the inspector to return to the finding. [Fixture provider](apps/web/lib/fixture-provider.ts)

### Screens still using fixtures or external dependencies

- **Research Desk (`/`) offline fallback & `fixture_only` Council**: Uses synthetic `DEMO DATA` when FastAPI is unavailable or when external LLM credentials (`SENTRA_MODEL_BASE_URL`, `SENTRA_MODEL_API_KEY`) are not configured.
- **Forecast (`/forecast`) & Risk Lab (`/risk`)**: Support importing labelled `DEMO DATA` synthetic prices (`Load synthetic prices`) until a licensed market price feed is configured.
- **Settings (`/settings`) & reading modes**: Theme (`dark` / `light`), reading mode (`Standard` / `Plain language` / `Detailed IDs`), and Tamil explanation toggle (`தமிழ்` with English fallback disclosure) persist in browser `localStorage` and share identical numbers, qualifiers, versions, and citations; server-backed user profile sync awaits multi-user auth.
- **External providers & remote hosting**: Live SEC EDGAR ingestion requires `SENTRA_SEC_USER_AGENT`, live LLM Council calls require `SENTRA_MODEL_*` credentials, and remote deployment requires hosting `apps/api` on a stateful Python host, setting `SENTRA_API_ORIGIN`, and configuring the shared API token on both hosts as described below.

## Deploy frontend + stateful FastAPI backend (Vercel + Docker/Render)

When `apps/web` is deployed on Vercel alone, `SENTRA_API_ORIGIN` is unset and defaults to `http://127.0.0.1:8000` (unreachable inside Vercel serverless functions), so Research Desk shows `"Backend unreachable"` and falls back to the Phase 2 synthetic fixture. Because Sentra persists SQLite runs, Vault versions, and SSE event streams across requests, host `apps/api` on a stateful container runtime rather than stateless serverless functions:

1. Deploy `apps/api` using [apps/api/Dockerfile](apps/api/Dockerfile) or [render.yaml](render.yaml). By default `render.yaml` uses Render's `free` plan with `SENTRA_DATA_DIR=/tmp/sentra-data`, `SENTRA_AUTO_SEED_DEMO=true`, and `SENTRA_AUTO_SEED_PRICES=true` (no credit card required; ephemeral SQLite re-seeds on cold boot), and auto-generates `SENTRA_API_ACCESS_TOKEN`. For persistent SQLite across restarts on Starter/paid plans, switch to `plan: starter`, mount a disk at `/var/data`, and set `SENTRA_DATA_DIR=/var/data`. If Render rejects Docker builds or requires billing in your workspace, create a **Python 3** free service (`Root Directory: apps/api`, build `pip install uv && uv sync --frozen --no-dev`, start `.venv/bin/uvicorn sentra_api.main:app --host 0.0.0.0 --port $PORT`, `SENTRA_DATA_DIR=/tmp/sentra-data`) or deploy `apps/api/Dockerfile` on Koyeb / Railway / Hugging Face Spaces.
2. In your Vercel project settings for `apps/web`, set `SENTRA_API_ORIGIN=https://<your-deployed-api-host>` and `SENTRA_BACKEND_ACCESS_TOKEN` to the same value as the API's `SENTRA_API_ACCESS_TOKEN`, then redeploy. The token is attached by the server-side proxy and is not sent to browser code. If configuring services manually, use the same randomly generated token of at least 32 non-whitespace characters on both services.
3. For local two-container execution, set `SENTRA_API_ACCESS_TOKEN` in your shell and run `docker compose up --build` using [compose.yaml](compose.yaml). Compose passes the value to the API and its server-side web proxy.

## Verify the frontend

Run these commands from `apps/web`. The browser suite starts its own production server on loopback port 4176 and saves screenshots under `test-results/`.

```sh
npm run lint
npm run typecheck
npm run build
npx playwright install chromium --only-shell
npm run test:e2e
```

## Run and verify the Python backend

Use Python 3.12 and `uv` in `apps/api`:

```sh
uv --directory apps/api sync --frozen
uv --directory apps/api run uvicorn sentra_api.main:app --reload
```

Or exercise the Atlas CLI directly against the synthetic test twin (imports twice, preserves one version, and retrieves two hand-checked facts):

```sh
apps/api/.venv/bin/sentra-atlas --data-dir /tmp/sentra-smoke import-doc \
  --manifest apps/api/fixtures/synthetic_twin/manifest.json \
  --file apps/api/fixtures/synthetic_twin/filing.html
apps/api/.venv/bin/sentra-atlas --data-dir /tmp/sentra-smoke import-doc \
  --manifest apps/api/fixtures/synthetic_twin/manifest.json \
  --file apps/api/fixtures/synthetic_twin/filing.html
apps/api/.venv/bin/sentra-atlas --data-dir /tmp/sentra-smoke evidence \
  --company-id company-a-synthetic --as-of 2026-05-21
```

Run backend lint, strict type checks, and tests from the repository root:

```sh
apps/api/.venv/bin/ruff check --config apps/api/pyproject.toml apps/api/src apps/api/tests
apps/api/.venv/bin/mypy --config-file apps/api/pyproject.toml apps/api/src apps/api/tests
apps/api/.venv/bin/pytest -c apps/api/pyproject.toml apps/api/tests -v
```

## Try Market Shock Lab

From the repository root, prepare a local API with a synthetic original filing, its amendment and a published Council report. Using the same data directory for both commands lets Vault retain versions across restarts.

```sh
uv --directory apps/api sync --frozen
export SENTRA_DATA_DIR="$(mktemp -d)"
apps/api/.venv/bin/python apps/api/examples/seed_shocklab.py
apps/api/.venv/bin/uvicorn sentra_api.main:app --host 127.0.0.1 --port 8000
```

Start the web app in a second terminal using the Research Desk instructions above, then open **ShockLab**. The Next.js server connects to the local API. Set `SENTRA_API_ORIGIN` in the web server environment if the backend uses another origin.

1. Select the seeded report, choose **Imported document**, select **Amended FY26 results (DEMO DATA)**, and set the research cutoff to **2026-06-06**. Processing the amendment creates v2. Compare the FY26 revenue cells (₹1,200 crore and ₹1,150 crore) and growth receipts (20% and 15%). Expand either version to inspect its filings and operand IDs.
2. Submit an **Unverified note** with an unsupported rumour. The event history records Shield's reason and the factual report stays at v2.
3. Select **Hypothetical scenario**, enter a ₹250 paper exposure and an assumed −4% change. The simulation records a ₹10 paper loss. Reload to inspect the assumptions, outcome and audit record.

The version and event endpoints are documented under **Vault and ShockLab** in FastAPI's `/docs`. Automatic revisions currently cover a single verified revenue-growth claim. Other report shapes go to review. Genuine filing corrections require an independently sourced, matching checked cell. Source identity and permissions come from operator-provided manifests. The demo is designed for a local installation.

With the seeded API running, execute `npm run build` (or `npx next build --webpack` in environments blocking child-process loopback sockets) and `npm run test:shocklab` in `apps/web` to reproduce ShockLab, bearer-auth proxy checks, and full-stack (`fullstack.spec.ts` covering Research Desk, Evidence cell audit, Feed Quarantine review, Research Vault diff, Forecast, and Risk Lab) desktop and phone journeys (`npm run test:fullstack` runs `fullstack.spec.ts` alone). Each browser test creates fresh synthetic research runs.

## Run SentraBench

The `/bench` screen and `GET /api/evaluation/sentrabench` show the committed, measured [synthetic benchmark report](apps/api/src/sentra_api/evaluation/reports/synthetic-v1.json). Recompute its 17 hand-labelled API cases from the repository root:

```sh
PYTHONPATH=apps/api/src apps/api/.venv/bin/python -m sentra_api.evaluation.sentrabench \
  --output apps/api/src/sentra_api/evaluation/reports/synthetic-v1.json
```

The runner exits with a failure status when a case's decision or exact cited locator differs from its expected result. It uses a temporary database and the project-authored synthetic filing. [Submission review and demo script](docs/SUBMISSION.md)

## Probe one genuine RBI publication

With network access, run the local-only RBI MPC publication probe from the repository root:

```sh
PYTHONPATH=apps/api/src apps/api/.venv/bin/python -m sentra_api.evaluation.rbi_probe
```

It fetches the [5 August 2026 RBI release](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=63287) through Atlas, checks Shield acceptance, retrieves the policy-rate passage through Lens, and verifies that replay before Sentra observed the source excludes it. Source bytes stay in a temporary local database and are deleted on exit. This is one genuine macro-source smoke test, separate from the synthetic SentraBench score; it does not establish real-corpus accuracy for corporate filings. [Source permissions and assumptions](docs/DATA_SOURCES.md)

For the corporate-source findings, see the [Indian disclosure research](docs/INDIAN_DISCLOSURE_RESEARCH.md). A TCS FY2026 statement was probed locally, revealing and resolving a split PDF revenue cell. Sentra now types explicit non-monetary rows separately and requires checked value, locator and units before an external numeric fact enters Lens or passes Verifier. The original publication time and downstream data rights remain unresolved; the first-seen source version was tested only in a temporary local database.

### Sources, providers, and limitations

- **Synthetic test twin**: Project-authored HTML filing (`apps/api/fixtures/synthetic_twin/`) labelled `DEMO DATA` and `is_synthetic=true`.
- **SEC EDGAR (`sec-edgar`)**: Configured in `sentra_api.atlas.sec_edgar` for Infosys Limited (`CIK 0001067491`, Form 6-K) under SEC Fair Access Policy (`User-Agent: OrgName contact@domain`, max 10 req/s, local caching). Live automated fetch requires setting `SENTRA_SEC_USER_AGENT` with a valid non-`noreply` contact email; raw third-party filing bytes are retained locally in gitignored `apps/api/data/` with `public_export="denied"`.
- **RBI publications (`rbi-publications`)**: A genuine monetary-policy HTML publication was exercised locally through Atlas, Shield and Lens. The [RBI copyright policy](https://rbi.org.in/scripts/Disclaimer.aspx) allows attributed, accurate reproduction of RBI-produced content with exclusions. The probe sets model processing to `unknown` and public export to `denied`; it does not send RBI content to a model provider or commit the raw document.
- **External model provider (`model-provider`)**: Supports `fixture_only` (`DeterministicFixtureProvider`, zero API keys required) and optional OpenAI-compatible live endpoints via `SENTRA_MODEL_BASE_URL`, `SENTRA_MODEL_API_KEY`, and `SENTRA_MODEL_NAME`. Live model calls are blocked unless every eligible source document has `permissions.model_processing == "allowed"`, and unconfigured live requests fail explicitly (`503`) without publishing a report.
- **Coding assistance & scope**: Codex and Antigravity assisted with research, design, implementation, and tests. The product scope is educational research and paper simulation only, excluding brokerage, order execution, and personalized recommendations.
