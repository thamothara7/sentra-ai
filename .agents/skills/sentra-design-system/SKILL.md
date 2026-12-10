---
name: sentra-design-system
description: Sentra research workspace design system, semantic tokens, keyboard and mobile inspector flows, accessible charts/tables, and real API state guidelines grounded in docs/DESIGN.md.
---

# Sentra Design System

Use [docs/DESIGN.md](../../../docs/DESIGN.md) as the design source of truth, alongside [docs/UX_FLOWS.md](../../../docs/UX_FLOWS.md), [docs/COMPONENTS.md](../../../docs/COMPONENTS.md), and [docs/UI_AUDIT.md](../../../docs/UI_AUDIT.md).

## Core Principles

1. **Report first, evidence one click away**: Open on the reading-order report (`/`), link every factual claim to its exact source locator (`page`, `table`, `row`, `column`, `cell_id`) and Quant receipt, and preserve scroll/reading position.
2. **Keep provenance, sentiment, and eligibility separate**: Pair status icons with explicit text labels (`DEMO DATA`, `GENUINE FILING`, `MIXED`, `PAPER SIMULATION`, `Supported calculation`, `Insufficient evidence`, `eligible`, `quarantined`, `rejected`).
3. **Zero hidden horizontal overflow**: Wide tables scroll inside keyboard-focusable (`tabIndex={0}`, `role="region"`, `aria-label`) `.data-table-wrap` containers; documents never exceed viewport width (`1440×900`, `1280×800`, `768×1024`, `390×844`, `320×720`).

## References

- [Design tokens & typography](references/tokens.md)
- [Keyboard, modal & mobile interactions](references/interactions.md)
- [Tables, charts & real API states](references/charts-and-states.md)
- [Accessibility & screenshot verification](references/accessibility.md)
