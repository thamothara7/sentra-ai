# Trust boundaries and controls

The protected assets are research integrity, private uploads, provider credentials and the historical record. Inputs include external filings, third-party stories, user-submitted shocks and model responses. The principal failure for this product is publishing an unsupported claim with a convincing citation.

| Boundary | Planned enforcement | Acceptance example |
| --- | --- | --- |
| Import to extraction | Validate format and size, bound parser time and memory, isolate extraction from secrets and outbound network. Source fetching belongs to a restricted adapter. | A malformed or oversized file produces a recorded rejection. The worker cannot request a provider action. |
| Extracted content to evidence | Validate typed fields, dates, scope, source identity and independence. Preserve contradictory evidence and review decisions. | Five syndicated stories count as one origin. An authentic negative disclosure can still be accepted. |
| Evidence to Council | Supply an immutable eligible bundle and a narrow read interface. Model output only proposes claims. | Document text cannot authorize tools or select a new data destination. |
| Candidate to published report | Resolve each locator, check entity, time, unit, scope and formula, then evaluate what the passage entails. Send ambiguous claims to review or label them unresolved. | A real citation pointing to the wrong period fails. An unsupported profitability inference stays out of the factual summary. |
| Scenario to research history | Separate scenario assumptions from factual inputs. Record origin, parent version, decision and changed dependencies. | A hypothetical rate change affects its own simulation. It cannot become evidence of a central-bank announcement. |
| API to storage and telemetry | Require the configured instance token for API reads and writes, redact secrets and private content from traces, enforce request budgets and preserve source permissions on export. Per-user scoping remains future work. | Missing or incorrect bearer credentials receive 401 before an API handler runs. |

A content hash identifies the bytes inspected. Source authentication, accounting context and claim verification are additional checks. A classifier can prioritize review, and its errors should be measured on both genuine and suspicious examples.

## API access token

When `SENTRA_API_ACCESS_TOKEN` is configured, the backend requires `Authorization: Bearer <token>` for every `/api/*` route. `OPTIONS` requests pass through for CORS preflight; `/health` remains public for container health checks. Tokens must contain at least 32 non-whitespace characters. FastAPI stores the setting as a secret value and compares credentials with a constant-time comparison.

The Next.js catch-all backend proxy attaches `SENTRA_BACKEND_ACCESS_TOKEN` server-side. Set it to the same value as `SENTRA_API_ACCESS_TOKEN`; do not prefix it with `NEXT_PUBLIC_`. The Render blueprint generates the API token, which the operator then copies to the web host. Local Compose uses the same `SENTRA_API_ACCESS_TOKEN` environment variable for both services. If the API token is unset, the API remains open for local development and existing test clients.

This is a shared installation token. It protects an exposed API from unauthenticated requests but does not identify individual users, scope records by user, or replace an authentication and authorization system for multi-user private uploads. Public deployments must configure it on both services.
