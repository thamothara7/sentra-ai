"use client";

export default function ErrorBoundary({ reset }: { reset: () => void }) {
  return (
    <main className="empty-report">
      <h1>Workspace unavailable</h1>
      <p className="muted">The requested view encountered a rendering or network error.</p>
      <button className="text-action" onClick={reset}>
        Try again
      </button>
    </main>
  );
}
