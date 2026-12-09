"use client";

export default function ErrorBoundary({ reset }: { reset: () => void }) {
  return (
    <main className="empty-report">
      <span className="demo">DEMO DATA</span>
      <h1>Report unavailable</h1>
      <p className="muted">The workspace could not display this report.</p>
      <button className="text-action" onClick={reset}>
        Try again
      </button>
    </main>
  );
}
