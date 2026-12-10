# Semantic Tokens & Typography

Defined in [apps/web/app/globals.css](../../../../apps/web/app/globals.css) matching [docs/DESIGN.md](../../../../docs/DESIGN.md):

| Token | Dark | Light | Purpose |
| --- | --- | --- | --- |
| `--canvas` | `#0B0F14` | `#F8FAFC` | Workspace & reading surface |
| `--surface` | `#111820` | `#FFFFFF` | Rail, cards, & inspector |
| `--raised` | `#1B2530` | `#E8EEF3` | Hover states, formulas, alerts |
| `--ink` | `#F1F5F9` | `#14202B` | Primary findings & tabular numbers |
| `--muted` | `#A0AFBF` | `#435468` | Secondary metadata & labels |
| `--accent` | `#5EEAD4` | `#006B60` | Actions, active selection, focus ring |
| `--on-accent` | `#0B0F14` | `#FFFFFF` | Text on filled primary buttons |
| `--supported` | `#86E6BB` | `#116641` | Supported calculation / eligible status |
| `--review` | `#F4C374` | `#805100` | Insufficient evidence / pending review |
| `--rejected` | `#FDA4A4` | `#A22939` | Rejected status & validation errors |
| `--outline` | `#728397` | `#637488` | Control & input boundaries |

## Typography & Spacing

- **Fonts**: `GeistSans` for reading prose; `GeistMono` with `font-variant-numeric: tabular-nums` for metrics, tables, formulas, and identifiers.
- **Scale**: 4 px grid; 60 px toolbar and 218 px collapsible rail on desktop; 44 px minimum touch targets on mobile (`<= 600px`).
- **Focus rings**: 2 px solid `--accent` outline with 3 px offset on `:focus-visible`.
