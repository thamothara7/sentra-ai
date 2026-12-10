# Accessibility & Screenshot Verification Checklist

1. **Automated & browser checks**:
   - Run `npm run lint`, `npm run typecheck`, `npm run build` (or `npx next build --webpack` in loopback-restricted sandboxes), `npm run test:e2e`, and `npm run test:shocklab` (which runs `shocklab.spec.ts` and `fullstack.spec.ts`).
   - Assert zero Axe violations (`@axe-core/playwright`) on both `1440×900` desktop and `390×844` phone across dark and light themes.
2. **Responsive reflow**:
   - Inspect `1440×900`, `1280×800`, `768×1024`, `390×844`, and `320×720` CSS viewports.
   - Verify `document.documentElement.scrollWidth === window.innerWidth` on every route and test keyboard scrolling (`ArrowRight`) inside `.data-table-wrap`.
3. **Manual checks**:
   - Confirm a reader can identify source version, reporting scope, period, unit, publication/first-observation timestamps, and quarantine/candidate review reasons.
   - Record observed results and screenshots in [docs/UI_AUDIT.md](../../../../docs/UI_AUDIT.md) and [docs/PROGRESS.md](../../../../docs/PROGRESS.md).
