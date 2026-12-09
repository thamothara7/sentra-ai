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

## Run and verify the Python backend (Atlas, Shield, Lens, Verifier, Council, Quant, Forecast, Risk)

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

### Sources, providers, and limitations

- **Synthetic test twin**: Project-authored HTML filing (`apps/api/fixtures/synthetic_twin/`) labelled `DEMO DATA` and `is_synthetic=true`.
- **SEC EDGAR (`sec-edgar`)**: Configured in `sentra_api.atlas.sec_edgar` for Infosys Limited (`CIK 0001067491`, Form 6-K) under SEC Fair Access Policy (`User-Agent: OrgName contact@domain`, max 10 req/s, local caching). Live automated fetch requires setting `SENTRA_SEC_USER_AGENT` with a valid non-`noreply` contact email; raw third-party filing bytes are retained locally in gitignored `apps/api/data/` with `public_export="denied"`.
- **External model provider (`model-provider`)**: Supports `fixture_only` (`DeterministicFixtureProvider`, zero API keys required) and optional OpenAI-compatible live endpoints via `SENTRA_MODEL_BASE_URL`, `SENTRA_MODEL_API_KEY`, and `SENTRA_MODEL_NAME`. Live model calls are blocked unless every eligible source document has `permissions.model_processing == "allowed"`, and unconfigured live requests fail explicitly (`503`) without publishing a report.
- **Coding assistance & scope**: Codex and Antigravity assisted with research, design, implementation, and tests. The product scope is educational research and paper simulation only, excluding brokerage, order execution, and personalized recommendations.
