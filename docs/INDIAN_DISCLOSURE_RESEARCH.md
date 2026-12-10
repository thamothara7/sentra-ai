# Indian corporate disclosure research — 10 December 2026

## Decision

Use a company-hosted statement for **local, non-commercial extraction validation**, with source bytes deleted after the probe. Keep public demonstrations on project-authored fixtures until rights for excerpt display, model processing and redistribution are established. Treat exchange XBRL as the preferred structured input only when its access agreement covers Sentra's intended use. Do not infer a historical publication timestamp from a PDF's reporting period or current web availability.

This decision follows an actual one-page TCS statement probe and a review of primary source pages and terms. It does not claim that Sentra has been licensed for a public Indian filing corpus.

## Primary sources and access

| Route | Evidence from the source | Sentra decision |
| --- | --- | --- |
| [SEBI corporate-filings directory](https://www.sebi.gov.in/curation/corporate_filings.html) | Points readers to NSE and BSE financial-result filings. | Use for discovery and source reconciliation; it does not grant feed or redistribution rights. |
| [NSE integrated-filing circular](https://nsearchives.nseindia.com/web/sites/default/files/inline-files/NSE_Circular_02042025_0.pdf) and [XBRL information](https://www.nseindia.com/static/companies-listing/xbrl-information) | The April 2025 circular directs listed entities to submit Integrated Filing–Financial XBRL on the same day as PDF results. NSE publishes multiple financial-result taxonomies, including Ind AS, banking and NBFC variants. | XBRL is promising for typed periods, units and scope. Obtain an authorized instance and taxonomy package before an Arelle integration claim. |
| [NSE data policy](https://www.nseindia.com/static/market-data/nse-data-policy) and [corporate-data product](https://www.nseindia.com/static/market-data/corporate-data-subscription) | Corporate data falls within the policy's broad market-data definition. Subscriber use and redistribution depend on the relevant agreement; a paid end-of-day corporate-announcement product is listed. | Do not assume a public search page or downloadable file permits automated feed use, downstream model processing, public display or a paper simulator. Keep NSE data out of those paths until the applicable terms are reviewed. |
| [TCS FY2026 consolidated profit-and-loss PDF](https://www.ar.tcs.com/files/splits/consolidated-statement-of-profit-and-loss.pdf), [standalone PDF](https://www.ar.tcs.com/files/splits/standalone-statement-of-profit-and-loss.pdf), and [TCS terms](https://www.tcs.com/who-we-are/legal/legal-disclaimer) | The split PDFs are directly readable. TCS authorizes personal, non-commercial viewing and downloading while restricting public reproduction and distribution. | Local temporary parser probe only. No raw PDF, extracted passage corpus or document screenshot in git or the public UI. Set model-processing and public-export permissions to unknown/denied until separately established. |
| [TCS AGM document list](https://www.tcs.com/investor-relations/events/tcs-thirty-first-agm) | Lists the integrated annual report and stock-exchange submission dated 15 May 2026. | Useful publication evidence for that listed report. It does **not** establish when the later-generated split-PDF bytes became available. |
| [Infosys annual-report page](https://www.infosys.com/investors/reports-filings/annual-report/annual-reports.html) and [terms](https://www.infosys.com/terms-of-use/) | A report is listed, but the direct PDF returned HTTP 403 to our local probe. Terms restrict copying and distribution. | No bypass, scraping workaround, or public fixture from the blocked file. |

The public [NSE iXBRL view for a TCS quarterly consolidated filing](https://nsearchives.nseindia.com/corporate/ixbrl/INTEGRATED_FILING_INDAS_173420_09072026183620_iXBRL_WEB.html) illustrates why Sentra must keep **quarterly versus annual**, **consolidated versus standalone**, and **lakhs versus crores** separate. Its web rendering is not evidence that a raw XBRL instance is available to our backend under usable terms. [Arelle](https://arelle.org/arelle/documentation/) supports XBRL contexts, units and taxonomy packages; its compatibility with this Indian filing path remains untested. [Docling](https://docling-project.github.io/docling/concepts/serialization/) is a candidate for difficult PDF tables, but its own documentation warns that Markdown serialization loses merged-cell structure. Benchmark structured export against a hand-checked source before adding it.

## Measured TCS extraction probe

The local probe fetched the one-page consolidated PDF in memory over HTTPS (HTTP 200, 186,929 bytes, SHA-256 `bab85913346f23dd3dacb87fe120c8a0dc41bc22c9adb10f04f29afc9f466d34`). The PDF contained one detected table with 50 extracted rows. Before the parser fix, pdfplumber placed the FY2026 revenue value on an unlabelled continuation row, and Atlas produced **67 candidate facts with only FY2025 revenue**. This was a silent omission rather than an import error.

Atlas now joins a displaced numeric cell only when the prior labelled row has another numeric cell and the PDF's extracted text independently puts the label and both values on **one line**. After that repair, the same PDF entered through `/api/imports/multipart` in a temporary `TestClient` database with **68 candidate facts, one passage and two hand-checked revenue facts**:

| Scope | Year ended 31 March 2026 | Year ended 31 March 2025 | Physical PDF locator |
| --- | ---: | ---: | --- |
| Consolidated revenue, ₹ crore | 267,021 | 255,324 | Split PDF page 1, table 1 |
| Standalone revenue, ₹ crore | 220,938 | 214,853 | Separate standalone PDF; source comparison only |

The consolidated values are visible in the [company statement](https://www.ar.tcs.com/files/splits/consolidated-statement-of-profit-and-loss.pdf); the standalone values are in its [separate statement](https://www.ar.tcs.com/files/splits/standalone-statement-of-profit-and-loss.pdf). The consolidated year-over-year change computes to about **4.58%**; substituting the standalone pair yields about **2.83%**. That difference is a concrete scope-mismatch test, not a recommendation or a forecast.

The probe deliberately set publication time to `unknown`. Shield returned `quarantined` with the `unknown_publication_time` rule, so the source cannot enter a dated factual bundle. The company lists an annual report on 15 May, while the split-PDF HTTP response had a 22 June last-modified date; these are different evidence about availability. We did not establish byte identity with the May report. All downloaded bytes and the SQLite database were deleted when the temporary probe exited.

**Important limit:** 68 parsed numbers are *candidates*, not 68 verified financial facts. The page also contains per-share amounts and share counts; a table-wide ₹-crore default could assign wrong units to those rows. Only the two revenue values were hand-checked. A known publication date alone must not promote the remaining numbers into publishable evidence.

## Engineering decisions for the next build

1. **Gate numeric publication at the fact level.** For externally sourced PDFs, expose only hand-checked facts or facts validated against an authorized structured source. Keep all other parsed cells in a review state. Preserve the raw cell, unit, scope, period and exact locator separately.
2. **Add row-level unit typing.** Identify currency, scale, percentages, per-share units and share counts by statement section and row. Reject or abstain on unknown units; do not inherit the table's default unit for every row.
3. **Prove the source version and its availability.** Link the exact PDF hash to a dated company/exchange record when possible. Use `public` cutoff only with credible publication evidence and `replay` cutoff only after Sentra actually observed that version. Until then, keep `publication_time_status=unknown`.
4. **Test competing evidence.** Add a rights-permitted, hand-labelled set with consolidated/standalone near matches, different years, units, corrections and genuine adverse disclosures. Track recall, wrong-scope matches, numeric correctness, unsupported-publication rate and mistaken quarantines separately. SentraBench's 17 synthetic cases are not a real-corpus estimate.
5. **Measure technology upgrades.** Try Arelle only on an authorized XBRL instance; compare it with the current PDF baseline. Try Docling's structured table export on the same local-only pages and score exact cells, scopes, units and page references before installing it into the runtime.

The immediate priority is the fact-level publication gate. The real-source probe showed that a page can parse successfully while still producing many unsafe candidate values.
