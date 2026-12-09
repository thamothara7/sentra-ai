# Components for the research workspace

Use this inventory with the [design tokens](DESIGN.md), [screen states](UX_FLOWS.md) and [annotated wireframes](WIREFRAMES.md). The first frontend build needs the shell, report context, finding, receipt and evidence inspector. The remaining components belong to the phase that supplies their data.

| Component | Data and ownership | Behavior and acceptance check |
| --- | --- | --- |
| Application shell and command dialog | Client owns navigation, expanded rail and active destination. | Skip to main content. Label the current route. A visible search trigger and keyboard shortcut open the same dialog. Restore focus on dismissal. |
| Research request | Form owns draft issuer, scope, as-of date and question. Backend returns a run ID or field errors. | Label controls, preserve failed input and focus the linked error summary on invalid submission. |
| Report context | Run snapshot owns company, scope, cutoff, version and data mode. | Display above findings and carry into every detail view. A later filing cannot silently change the context. |
| Finding and citation control | Backend supplies statement, claim type, verification decision, claim ID and evidence IDs. | State the type and decision separately. Name the citation for the finding. Carry the originating control and scroll position into the inspector. |
| Evidence inspector | Source version, locator, original period, row and column, unit, value, rights and timestamps. | Render the cited excerpt with its headers. Handle restricted display, loading, missing and failed retrieval separately. “Source unavailable” keeps the claim and its recorded history inspectable. |
| Calculation receipt | Backend owns formula version, operands, units, rounding and result. | Display values in original context and link each operand to its exact source. Show a reason for an undefined value. |
| Financial table | Data provides row/column labels, scale and reporting scope. | Use a caption, scoped headers and aligned tabular numerals. Sorting exposes direction. Mark cited cells in text. On small screens scroll the table locally or present equivalent labelled rows. |
| Decision label | Typed dimension and value, reason and decision time. | Source eligibility, claim support and sentiment each get their own label. “Quarantined” opens the review reason. An accepted source can carry a negative finding. |
| Stage timeline | Durable run or event ID, ordered sequence, stage, time and error. | Record actual transitions, deduplicate after reconnect and announce meaningful stage changes politely. Include a link to the stored result after completion. |
| Council argument | Agent role, short argument, assumptions, evidence and counterargument. | Expand an argument without shifting focus away. Cite the underlying material. A failed role has an explicit status. |
| Graph and relationship list | Versioned nodes plus directed, typed edges. | Provide a keyboard-operable list with origin, relationship and destination. Preserve the selected claim when switching views. |
| Forecast and risk results | Backend supplies event or scenario, unit, horizon, sample size, baseline and computed output or abstention. | Pair charts with a table and explanation. Mark assumed values and paper outcomes at their point of use. Format a missing estimate as unavailable. |
| Shock submission | Client owns draft and submission key. Backend owns type, event ID, lineage and disposition. | Require explicit scenario mode. Reuse the submission key on retry. Link to the existing receipt when an event has already been recorded. |
| Version comparison | Parent and child snapshots, changed claims, reason and per-version receipts. | Match by claim lineage. Label value, unit and direction in words or symbols. Show added and withdrawn claims explicitly. On mobile group by finding before version. |
| State message | Data owner supplies reason, last good snapshot, retry availability and timestamp. | Distinguish empty, loading, stale, restricted, failed and insufficient evidence. Only show actions that can resolve or explain the state. |

## Phase 2 fixture contract

Use one fixture provider for all consumers. The synthetic v1 report uses the same two cells in the finding, receipt and inspector. Keep a second fixture with a missing locator and a supported revenue finding alongside an unresolved profitability question. A future API adapter should be able to supply the same view data. The wireframe's June correction belongs to the later ShockLab flow.

| Object | Minimum fields used by the reader |
| --- | --- |
| Report snapshot | Run and version ID, issuer, cutoff with timezone, reporting scope, mode, findings. |
| Claim | Claim ID, type, statement, verification decision, evidence and receipt IDs, missing-evidence reason when applicable. |
| Evidence | Evidence and document version IDs, issuer, period, currency and scale, page/table/row/column or passage locator, publication and observation times, source and display permissions. |
| Receipt | Calculation ID and formula version, ordered operand evidence IDs, normalized units, result and presentation precision. |

Keyboard acceptance requires retrieving both operands, distinguishing the unresolved claim and returning to the original citation. A visual screenshot can verify placement. Browser interaction and assistive-technology testing will verify behavior during implementation.
