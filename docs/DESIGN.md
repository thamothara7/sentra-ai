# Sentra research workspace

Design for the person who has just asked “Where did that figure come from?” Keep the report in reading order and put its evidence within one action of the sentence. A beginner can read the explanation first. A reviewer can immediately inspect units, reporting scope and original wording.

## Research Desk

On desktop, use a collapsible navigation rail, a central report and a contextual evidence inspector. Place company, reporting scope, as-of date and data mode together above the findings. A citation opens its exact passage or table cells with row and column headings. Preserve reading position as the inspector changes. Show the primary source link when the source permits it.

On tablet, give the report the available width and open evidence on demand. On mobile, use a titled full-width evidence view with a close control. Return focus to the citation on close. A wide financial table may scroll within its own region. Keep the rest of the page within the viewport.

## ShockLab

The input form asks for the event, source, date and whether the submission is hypothetical. After submission, show the backend decision, its reason and the affected findings. A quarantined item has a review record. An accepted correction has a version comparison. A scenario has a labelled simulation result. Preserve these distinctions in the history as well as on the result screen.

## Visual system

| Token or pattern | Direction |
| --- | --- |
| Canvas, surface, raised surface | `#0B0F14`, `#111820`, `#1B2530` |
| Text, secondary text, accent | `#F1F5F9`, `#94A3B8`, `#5EEAD4`. Reserve accent for actions, selection and focus. |
| Type | Geist Sans for reading, Geist Mono with tabular figures for comparable values. Print scale and currency in table headers. |
| Layout | 4 px spacing scale, 6–10 px control radii, approximately 224 px expanded navigation and 56 px toolbar on desktop. |
| State | Pair status text with an icon. Keep sentiment, source eligibility and claim verification in distinct fields. A negative disclosure can be verified. |
| Movement | Use short transitions for panel entry and focus continuity. Respect reduced motion. Progress comes from recorded events. |
| Charts | Include units, time window, readable labels and an equivalent summary or data table. Use separate line patterns or direct labels for baseline and scenario. |

Target WCAG 2.2 AA across both themes. Test focus order, zoom/reflow, contrast, error identification and keyboard-only completion. For modal inspectors, move focus inside, contain it while open, support Escape and restore focus. Combine automated checks with hands-on browser testing. [WCAG 2.2](https://www.w3.org/TR/WCAG22/) · [WAI dialog pattern](https://www.w3.org/WAI/ARIA/apg/patterns/dialog-modal/) · [Playwright accessibility testing](https://playwright.dev/docs/accessibility-testing)

## Implementation tokens

Use semantic names across the shell, report and inspector. Text and focus colors below are intended for placement on canvas, surface or raised surface. For a filled accent control use the on-accent color.

| Name | Dark | Light | Use |
| --- | --- | --- | --- |
| `canvas` | #0B0F14 | #F8FAFC | Workspace and reading pane |
| `surface` | #111820 | #FFFFFF | Navigation and inspector |
| `raised` | #1B2530 | #E8EEF3 | Selected rows and contextual overlays |
| `text` | #F1F5F9 | #14202B | Findings and values |
| `muted` | #94A3B8 | #435468 | Secondary labels and metadata |
| `accent` | #5EEAD4 | #006B60 | Action text, selection and focus ring |
| `on-accent` | #0B0F14 | #FFFFFF | Text on filled actions |
| `supported` | #86E6BB | #116641 | Verified or eligible text with a status label |
| `review` | #F4C374 | #805100 | Pending review or insufficient evidence |
| `rejected` | #FDA4A4 | #A22939 | Rejection and field errors |
| `outline` | #728397 | #637488 | Control boundaries that must remain perceptible |

Use 12/16 px for short metadata, 14/20 px for controls and tables, 16/24 px for reading, 24/32 px for section titles and 32/40 px for report titles. At phone widths reduce the title to 24/32 px. Prefer system UI and monospace fallbacks when Geist is unavailable. Common spacing steps are 4, 8, 12, 16, 24 and 32 px. Use a 2 px focus ring offset by 2 px. Aim for 44 px touch targets. A 160 ms panel transition becomes instantaneous under reduced motion.

| Viewport | Navigation and report | Inspector or version comparison |
| --- | --- | --- |
| 1440 × 900 and 1280 × 800 | Expanded 224 px rail, 56 px toolbar, report flexes with available width. | Reserve roughly 360–400 px for open evidence. Keep both periods and their unit visible. Compare versions side by side. |
| 768 × 1024 | Collapse navigation to a menu. Keep full report width and preserve its scroll anchor. | Open evidence as a titled modal sheet. Stack comparisons when column headings would wrap. |
| 390 × 844 and narrower | Single column with 16 px gutters, visible menu and wrapping report context. | Use a full-width modal. Stack versions inside each finding. Only genuinely wide tables may scroll horizontally within their container. |

## Design decision

A table-first workspace makes it easy to scan filings, but tracing a sentence requires rediscovering which row the author used. The Research Desk therefore opens on the report and brings the cited cells to the reader. Evidence Explorer uses the table-first layout for a different task, finding records across documents. For ShockLab we chose a decision followed by a per-finding comparison so a judge can identify both the outcome and its cause on one screen.

The UI/UX Pro Max workspace search suggested a navigation rail, filterable data and a detail pane. Its focus-restoration and validation searches informed the inspector and submission flow. Sentra's existing type and color system supplies the visual identity. See [the reference revision](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill/tree/9ea32acb021f2a8cc1389cc941f9219c75d16e8e), [user journeys](UX_FLOWS.md), [component inventory](COMPONENTS.md) and [wireframes](WIREFRAMES.md).

## Skills worth using

| Stage | Skill | Specific job in Sentra |
| --- | --- | --- |
| Design exploration | UI/UX Pro Max | Compare two workspace layouts against the task of tracing a reported figure. Keep the selected palette and type in this brief. Upstream documents the Codex option for its CLI. [Maintainer guide](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) |
| First interface | Anthropic Frontend Design | Turn the brief into an intentionally typeset research document and inspector. This is the first design skill to add for the current repository. [Skill instructions](https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md) |
| Rendered interface critique | Impeccable | Review one completed flow for hierarchy, crowded table cells and unclear decision copy. Apply findings to the existing tokens. [Impeccable](https://github.com/pbakaus/impeccable) |
| React performance | Vercel React Best Practices | Inspect the request sequence for opening a report and its evidence. Measure the graph viewer's effect on the initial bundle. [Vercel skills](https://github.com/vercel-labs/agent-skills) |
| Interaction review | Vercel Web Design Guidelines | Review controls, labels, keyboard paths and feedback before manual acceptance testing. [Web interface guidelines](https://github.com/vercel-labs/web-interface-guidelines) |
| Visual and functional QA | OpenAI Playwright Interactive | Inspect real viewports and reproduce interaction failures when its runtime prerequisites are available. Keep repeatable journeys in project Playwright tests. [Skill instructions](https://github.com/openai/skills/blob/main/skills/.curated/playwright-interactive/SKILL.md) |

These recommendations are based on upstream scope. No comparative usability study has been run on Sentra. Choose one design lead per phase. In the first usability check, give a new reader a report with one supported claim and one unresolved claim. Ask them to locate the supporting cell and explain why the second claim is unresolved. Record wrong turns and whether the task can be completed with a keyboard at 390 px and 1440 px.
