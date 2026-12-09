# Source registry

The first backend milestone needs one genuine document whose intended use can be documented. A local import accepts authorized material with a source manifest. File possession alone does not establish public redistribution rights.

| Candidate | Useful input | Decision before use |
| --- | --- | --- |
| Company investor relations | Financial results, audited annual reports, corrections | Record the issuer's terms for the selected document, retention, excerpt display and sending text to a model provider. |
| NSE and BSE disclosures | Exchange timestamps, financial results, structured filings when available | Verify each access path, entitlements and display rights. An MCP endpoint is an interface and requires its own access review. [NSE data policy](https://www.nseindia.in/static/market-data/nse-data-policy) |
| RBI and MoSPI | Dated macro series and publications | Verify series, revision vintage and terms. RBI's policy describes attributed, accurate reproduction and exceptions for third-party material. Check the particular item and proposed transformations. [RBI copyright policy](https://rbi.org.in/scripts/Disclaimer.aspx) |
| Permitted price provider | Historical prices and corporate actions | Record licence scope, adjustment method, exchange calendar and what can be shown publicly. |
| News feeds, including GDELT for discovery | Leads for events and sentiment | Identify the originating publisher and syndication chain. Check rights to the underlying article before retaining or displaying it. |
| Project-authored fixtures | Repeatable tests and offline demos | Label every fixture synthetic and keep that label when evidence is exported or displayed. |

For each version, store source URL, provider, entity, publication and retrieval times, reporting period, document hash, locator, usage basis and attribution. Record permissions for retrieval, retention, excerpt display, model processing and public export separately. Represent missing permissions and missing publication times explicitly. Public demo output should include only material permitted for that use.

No provider or specific filing has been approved, connected or tested in this repository for public redistribution. Phase 3 adds two verified import paths:

1. **Project-authored synthetic test twin** ([manifest](apps/api/fixtures/synthetic_twin/manifest.json), [filing](apps/api/fixtures/synthetic_twin/filing.html)): labelled `DEMO DATA` and `is_synthetic=true`, all five permissions (`retrieval`, `retention`, `excerpt_display`, `model_processing`, `public_export`) are `allowed`, with two hand-checked facts (`FY25 = 1000`, `FY26 = 1200` ₹ crore at page 14, table 2).
2. **Genuine SEC EDGAR Form 6-K target (Infosys Limited, CIK `0001067491`)** ([manifest template](apps/api/manifests/infosys-sec-6k.template.json), [SEC adapter](apps/api/src/sentra_api/atlas/sec_edgar.py)): SEC EDGAR public filings require a declared `User-Agent` header (`OrgName contact@domain`, max 10 requests/second, local caching encouraged). In the adapter's default manifest, `retrieval` and `retention` are `allowed`, `excerpt_display` is `restricted`, `model_processing` is `unknown` until issuer/model terms are confirmed, and `public_export` is `denied` so third-party filing bytes are not redistributed in git.

### Reproducible verification commands

Run the repeatable synthetic twin duplicate-import check from the repository root:

```sh
apps/api/.venv/bin/sentra-atlas --data-dir /tmp/sentra-verify import-doc \
  --manifest apps/api/fixtures/synthetic_twin/manifest.json \
  --file apps/api/fixtures/synthetic_twin/filing.html
apps/api/.venv/bin/sentra-atlas --data-dir /tmp/sentra-verify import-doc \
  --manifest apps/api/fixtures/synthetic_twin/manifest.json \
  --file apps/api/fixtures/synthetic_twin/filing.html
apps/api/.venv/bin/sentra-atlas --data-dir /tmp/sentra-verify evidence \
  --company-id company-a-synthetic --as-of 2026-05-21
```

Once a real contact email is supplied in `SENTRA_SEC_USER_AGENT` (SEC Fair Access Policy rejects `noreply` addresses), import a genuine Infosys Form 6-K into a local gitignored directory (`apps/api/data/`) with:

```sh
SENTRA_SEC_USER_AGENT="SentraResearch your.email@domain.com" \
  apps/api/.venv/bin/sentra-atlas import-sec-6k --cik 0001067491
```
