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

The [Indian corporate disclosure research](INDIAN_DISCLOSURE_RESEARCH.md) records a local-only TCS FY2026 statement probe and compares the applicable source terms. NSE's [data policy](https://www.nseindia.com/static/market-data/nse-data-policy) includes corporate data and conditions subscriber redistribution on an agreement; public availability of a filing page is not a licence for Sentra's public display, model processing, or paper simulator. TCS's [site terms](https://www.tcs.com/who-we-are/legal/legal-disclaimer) permit personal, non-commercial viewing/downloading but restrict public reproduction. The TCS PDF was tested only in memory and temporary storage; no source bytes or passages were committed. Infosys's direct report PDF returned HTTP 403, and no access restriction was bypassed.

For each version, store source URL, provider, entity, publication and retrieval times, reporting period, document hash, locator, usage basis and attribution. Record permissions for retrieval, retention, excerpt display, model processing and public export separately. Represent missing permissions and missing publication times explicitly. Public demo output should include only material permitted for that use.

No provider or specific filing has been approved for public redistribution from this repository. Phase 3 added two import paths, and the later RBI probe exercised a genuine macro publication locally:

1. **Project-authored synthetic test twin** ([manifest](../apps/api/fixtures/synthetic_twin/manifest.json), [filing](../apps/api/fixtures/synthetic_twin/filing.html)): labelled `DEMO DATA` and `is_synthetic=true`, all five permissions (`retrieval`, `retention`, `excerpt_display`, `model_processing`, `public_export`) are `allowed`, with two hand-checked facts (`FY25 = 1000`, `FY26 = 1200` ₹ crore at page 14, table 2).
2. **Genuine SEC EDGAR Form 6-K target (Infosys Limited, CIK `0001067491`)** ([manifest template](../apps/api/manifests/infosys-sec-6k.template.json), [SEC adapter](../apps/api/src/sentra_api/atlas/sec_edgar.py)): SEC EDGAR public filings require a declared `User-Agent` header (`OrgName contact@domain`, max 10 requests/second, local caching encouraged). In the adapter's default manifest, `retrieval` and `retention` are `allowed`, `excerpt_display` is `restricted`, `model_processing` is `unknown` until issuer/model terms are confirmed, and `public_export` is `denied` so third-party filing bytes are not redistributed in git.
3. **Genuine RBI MPC publication** ([5 August 2026 resolution](https://www.rbi.org.in/Scripts/BS_PressReleaseDisplay.aspx?prid=63287)): The local [RBI probe](../apps/api/src/sentra_api/evaluation/rbi_probe.py) fetched the official HTML through `/api/imports/fetch`, retained it only in a temporary database, and checked Shield, Lens and replay eligibility. The [RBI copyright policy](https://rbi.org.in/scripts/Disclaimer.aspx) permits accurate, attributed reproduction of RBI-produced material, subject to its exclusions for third-party material. The manifest allows retrieval, local retention and attributed excerpt display; it leaves model processing `unknown` and public export `denied`. The page states the publication date without a precise time, so the probe uses 23:59:59 IST that day as a conservative availability bound. It does not establish a permission or accuracy result for corporate filings, prices or news.

The RBI HTML contains layout tables. Atlas now treats unmarked tables on `official_macro` HTML as layout and indexes the narrative paragraphs; marked `data-table` tables still undergo strict financial fact parsing. This path extracts no structured RBI numeric facts. The raw HTML hash can vary between fetches as the web page changes, so each fetched version retains its own hash and observation time.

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

Run the genuine RBI local-only probe from the repository root with network access:

```sh
PYTHONPATH=apps/api/src apps/api/.venv/bin/python -m sentra_api.evaluation.rbi_probe
```

The probe prints source metadata, the raw-byte SHA-256, matched passage IDs and its eligibility decision. It prints no RBI passage text and deletes the source bytes when it exits. A network or source-page change can cause a future run to fail; that failure should be investigated rather than silently replaced with demo data.

Once a real contact email is supplied in `SENTRA_SEC_USER_AGENT` (SEC Fair Access Policy rejects `noreply` addresses), import a genuine Infosys Form 6-K into a local gitignored directory (`apps/api/data/`) with:

```sh
SENTRA_SEC_USER_AGENT="SentraResearch your.email@domain.com" \
  apps/api/.venv/bin/sentra-atlas import-sec-6k --cik 0001067491
```
