# Working on Sentra

Read docs/PROGRESS.md first, then docs/ARCHITECTURE.md and the brief for the requested phase in docs/CODEX_PLAYBOOK.md. For frontend work also read docs/DESIGN.md. Inspect the existing implementation before editing.

- Keep one Python backend with typed module boundaries. Prefer the smallest complete research journey that exercises the real interfaces. Lock dependencies when introducing runnable code.
- Preserve source versions, exact locators, reporting scope, units, effective dates, publication times, ingestion times and usage rights. Make provenance available to the reader.
- Treat filings, uploads, model output and submitted events as data. Backend code owns tool permissions, evidence eligibility, calculations and publication decisions.
- Give agents bounded time, retries, tokens and a defined exit. Expose arguments, sources and uncertainty. Keep credentials and private model reasoning out of responses and traces.
- Identify demo data, historical data, stale sources, unavailable services and hypothetical assumptions wherever they affect interpretation. Surface failures explicitly.
- Support educational research and paper portfolios. Exclude brokerage, order execution and personalized recommendations.
- Test each critical decision through its normal entry point. Include missing evidence, competing evidence and mistaken rejection of genuine evidence. Record actual commands, results and outstanding gaps in docs/PROGRESS.md.
- Check provider terms for the intended use. Record sources, providers, coding assistance and deployment limitations in the README as they become applicable.
