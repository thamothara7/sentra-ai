import type { KeyboardEvent } from "react";

// Native modal dialogs make the page inert, but Tab can still leave for browser chrome.
export function keepTabInDialog(event: KeyboardEvent<HTMLDialogElement>) {
  if (event.key !== "Tab") return;
  const controls = event.currentTarget.querySelectorAll<HTMLElement>(
    'a[href], button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), summary, [tabindex]:not([tabindex="-1"])',
  );
  const first = controls[0];
  const last = controls[controls.length - 1];
  if (!first) return;
  const active = document.activeElement;
  if (
    event.shiftKey &&
    (active === first ||
      !Array.from(controls).some((control) => control === active))
  ) {
    event.preventDefault();
    last.focus();
  } else if (!event.shiftKey && active === last) {
    event.preventDefault();
    first.focus();
  }
}
