# Interactions, Keyboard & Mobile Behavior

1. **Skip link & landmarks**: First tab stop on every route is the skip link (`Skip to Research Desk` or `Skip to main content`).
2. **Command launcher (`Cmd/Ctrl + K` & mobile menu)**: Opens modal `<dialog className="command">`, traps Tab/Shift+Tab via `keepTabInDialog`, supports ArrowUp/ArrowDown/Enter/Escape, and closes cleanly.
3. **Contextual Evidence Inspector**:
   - Desktop (`>= 1024px`): Non-modal `<aside className="side-pane inspector">` complementary region; keeps report readable alongside cited cells.
   - Tablet & Mobile (`<= 1023px`): Modal `<dialog className="sheet inspector">` sheet trapping Tab/Shift+Tab, supporting `Escape`, focusing `#inspector-heading`, and restoring focus to `#finding-citation` / `#source-citation` on close.
4. **Reduced motion**: `@media (prefers-reduced-motion: reduce)` sets `transition-duration: 0s !important` and `scroll-behavior: auto !important`.
5. **Reading modes**: Standard, Plain language (expands accounting terms such as `Consolidated`), and Detailed IDs preserve identical numeric values, qualifiers, versions, and evidence links.
