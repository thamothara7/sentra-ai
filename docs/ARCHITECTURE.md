# Sentra Core, from filing to finding

Imagine opening a report and reading “Revenue grew by 20%.” Three questions give the architecture its shape. Which two numbers were compared? Could a researcher have known both on the selected date? What happens if the company corrects one of them?

## Follow one question

This example uses a fictional company and synthetic figures.

1. **Start a run.** The reader picks Company A and an as-of date in the Research Desk. The Next.js frontend sends the request to FastAPI. The backend returns a run ID. The browser uses it to fetch results and receive progress events.
2. **Collect and screen.** Atlas imports an authorized filing, fingerprints its bytes and records where two table cells appeared. Shield checks whether the source and extracted facts are eligible for this use. A parsing failure leaves those cells unavailable.
3. **Find comparable inputs.** Lens finds annual consolidated revenue of ₹1,000 crore and ₹1,200 crore. Both figures must refer to Company A, the same currency and scale, and comparable reporting periods. A nine-month standalone figure would fail the comparison.
4. **Calculate and interpret.** Quant computes `(1200 − 1000) / 1000 × 100 = 20%`. Council receives both the result and the evidence. One analyst highlights growth, another asks about costs, and a skeptic checks comparability. The judge can conclude that revenue grew while leaving the profitability question open.
5. **Verify and publish.** Verifier resolves the cited cells and checks the calculation independently. The plain-language summary uses the accepted claims. Vault saves version 1 with the exact source and formula versions. Clicking the sentence in the frontend opens both cells.
6. **Handle a correction.** Suppose a later filing restates ₹1,200 crore to ₹1,150 crore. Once accepted, it supersedes the affected fact. The revised calculation gives 15%. The newer report explains the five-percentage-point revision. A reader opening version 1 still sees the original inputs. An anonymous message asserting the same correction creates a review event without changing the numbers.

## Where the work lives

One backend application owns nine logical modules. This is a **modular monolith**. The browser, a restricted document-processing worker and any external model provider have distinct access boundaries.

| Module | Input → output | Decision it owns |
| --- | --- | --- |
| Atlas | Authorized files or feeds → versioned passages and typed facts | Which entity, period, unit, source and location does this record describe? |
| Shield | Source records and extracted candidates → eligible, quarantined or rejected items | Can the item enter this research run? |
| Lens | Question, company, cutoff and eligibility → evidence bundle | Which permitted facts and passages answer this question? |
| Quant | Comparable facts or prices → calculation receipts | Which formula applies, and are its inputs valid? |
| Council | Evidence and receipts → arguments and proposed claims | Which explanations fit, and where do the analysts disagree? |
| Verifier | Proposed claim plus evidence → publication decision | Does the evidence support the precise statement? |
| Forecast | Dated features and resolved historical outcomes → probability or abstention | How frequently does a defined future event occur under the tested model? |
| Risk | Paper holdings and assumptions → exposures and stress results | How would the hypothetical portfolio behave under this scenario? |
| Vault | Research events and verified results → immutable versions and comparisons | What changed, when, and which evidence caused it? |

Forecast and Risk are optional branches of a research request. Their outputs go through the publication checks before appearing in a report. They require different inputs from a question about reported revenue.

Atlas stores extracted numeric cells as **candidates**. For an external filing, a source-level Shield decision does not validate every cell: Lens supplies only hand-checked cells to research, and Verifier rejects a directly cited unchecked cell or a numeric corporate assertion based solely on a passage. The hand-check binds value, locator, currency and unit scale to the original bytes. Evidence Explorer can show the remaining candidates with their review status; synthetic fixtures retain an explicit demo label.

## What an evidence graph stores

For the example, the filing contains two cells. Each cell identifies one financial fact. A calculation consumes the two facts, and its result supports the growth claim. These connections are the graph. Persist node IDs and typed edges in SQLite. A first implementation can find every affected claim by traversing those edges. NetworkX can provide traversal functions when useful.

Use directed edges with explicit meanings. A claim is `DERIVED_FROM` a calculation, a passage `SUPPORTS` or `CONTRADICTS` a claim, an explanatory note `QUALIFIES` it and a restatement `SUPERSEDES` the earlier fact. Record insufficient evidence as a verification decision. Link every published version to its specific claim and source versions. An additional filing can also introduce a previously missing fact. Invalidate affected company/metric/period queries as well as existing graph edges.

## Time, storage and recovery

- **Period and availability.** A quarter ending in September may be disclosed in November. Record the period or effective interval, publication time and the time Sentra first observed each version. For a public-information backtest, require credible evidence of publication by the cutoff. For a replay of what this installation actually knew, require observation by the cutoff too. Exclude ambiguous availability from dated conclusions.
- **Storage ownership.** SQLite owns runs, events, decisions and graph edges. Store permitted original bytes by content hash with access controls. Use Parquet snapshots for analytical tables and DuckDB to query them. Keep analytical writes under one owner for the initial deployment. A Qdrant index, when justified, is rebuildable from eligible source versions.
- **Durable runs.** A run binds the evidence snapshot, cutoff, formula and model versions, prompts and budgets. Give imports and submissions idempotency keys. Commit the published version and its event atomically. Use a durable event sequence so a reconnecting browser can resume. Save model outputs for inspection because a new model call may produce different wording. LangGraph checkpoints can resume unfinished steps. [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence)

## Technology choices and the experiment that earns each addition

| Start with | Candidate advance | Decision test |
| --- | --- | --- |
| Python 3.12 target, FastAPI, Pydantic, SQLite and a locked environment | LangGraph at Council integration | Stop a run after one analyst finishes. Resume and publish exactly one version. |
| Typed import and page-aware extraction | Docling tables and Arelle XBRL processing | Compare extracted values, units, period, scope and locators with hand-checked Indian filings. Inspect multi-page headers and restated comparatives. [Docling](https://docling-project.github.io/docling/) |
| SQL facts and BM25 passage search | Qdrant, BGE-M3 and a cross-encoder reranker | On the same held-out questions, compare exact-source recall at five results, false matches across periods, latency and memory. Qdrant supports combining ranked results. [Hybrid queries](https://qdrant.tech/documentation/hybrid-queries/) |
| Decimal financial arithmetic, NumPy for numerical series and a frequency baseline | Logistic regression, then LightGBM if justified | Walk forward through time. Keep overlapping outcome windows out of training and evaluate calibration on held-out dates. Compare Brier score, sample size and coverage including abstentions. [TimeSeriesSplit](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html) |
| Explicit paper exposure and loss calculations | CVXPY for constraint solving | Introduce a solver when the question requires finding a feasible allocation. Check known feasible and infeasible paper examples. |

TradingAgents and FinRobot already demonstrate specialist financial workflows. Sentra's engineering contribution is the join between a point-in-time evidence bundle, an independently checked claim and a revisable report. A comparison worth showing is whether the same analyst and model publish fewer unsupported claims with the verification gate enabled, alongside the number of valid claims the gate suppresses. [TradingAgents](https://github.com/TauricResearch/TradingAgents) · [FinRobot](https://github.com/AI4Finance-Foundation/FinRobot)
