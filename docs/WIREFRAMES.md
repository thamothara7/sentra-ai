# Research Desk and ShockLab wireframes

These static design studies use **DEMO DATA**. Company A, the filings, dates, values, decisions and processing history are fictional. Actions in the pictures describe intended interactions. The [flow specification](UX_FLOWS.md) covers the other states, and the [component inventory](COMPONENTS.md) defines the data behind them.

## Research Desk · Follow a finding to its source

**Desktop, 1440 × 900.** Read the claim in the center. “View revenue growth evidence” opens the right pane at the two operands. Both cells retain their period headers, row label, scale and filing locator. The profitability question remains visible while the reader checks the revenue claim.

![Research Desk wireframe with a 20% revenue increase, an unresolved profitability question and an inspector showing the two cited annual revenue cells.](wireframes/desk-desktop.png)

**Phone, 390 × 844.** Selecting the citation opens this modal evidence view. The title and close action come first, followed by the filing cells, arithmetic and source metadata. Dismissal restores the originating sentence. At tablet width use the same order in a sheet.

![Phone evidence inspector showing Company A v1, page 14 table 2, FY25 revenue of ₹1,000 crore, FY26 revenue of ₹1,200 crore, and the growth calculation.](wireframes/desk-phone.png)

| Earlier or exceptional state | What occupies the same space |
| --- | --- |
| New request | Company → scope → as-of date → question → Start research. |
| Run in progress | Request summary → last recorded stage → link to available evidence. |
| Closed inspector | Report expands up to its readable line length. Citation remains adjacent to its claim. |
| Source missing or restricted | Inspector retains the claim and version. Display the retrieval or rights decision and an applicable recovery action. |

## ShockLab · Follow a correction to the revised report

The submission starts with the selected parent version. Form reading order is submission type, event description, source or assumptions, relevant date and Submit. The next view shows the event ID and recorded stages. Once a corrected report is published, “Compare v1 and v2” opens the comparison below.

**Desktop, 1440 × 900.** Read the decision first, then check each changed figure across versions. “Compare filing cells” resolves the old FY26 figure to page 14, table 2 and its replacement to page 2, table 1 in the synthetic correction. “Compare calculations” shows that both versions use the same ₹1,000 crore FY25 base. The event record explains why the revision was published.

![ShockLab comparison of ₹1,200 and ₹1,150 crore in FY26 revenue, producing growth of 20% and 15%, with the correcting source and event history alongside.](wireframes/shock-desktop.png)

**Phone, 390 × 844.** Within each metric, read the prior value then its replacement. Open a receipt directly from that pair. The event record is available from the submission history.

![Phone ShockLab comparison with the two versions stacked under each metric and links to the evidence and calculation comparison.](wireframes/shock-phone.png)

| Other outcome | What the judge can inspect |
| --- | --- |
| Unsupported rumour | Quarantine reason, originating item, missing corroboration and link back to v1. |
| Instruction-bearing document | Screening decision, review ID and whether any extracted claims were eligible. |
| Hypothetical scenario | Assumptions, effective date and calculated paper results in a separate scenario view. |
| Interrupted run | Last acknowledged stage and event ID. Resuming returns to that submission. |

## Walkthrough for the first usability check

Give a reader the v1 finding and ask them to name the unit, identify both source columns and explain why profitability is unresolved. Then give them the June revision and ask which input changed and whether the May report would have known it. Record where they looked first, which task they could complete by keyboard and whether Close or Back restored their place. The drawings establish the expected answers. The runnable frontend will supply the interaction results.
