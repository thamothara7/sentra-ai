"use client";

import { useState, useSyncExternalStore } from "react";
import { WorkspaceShell } from "@/components/workspace-shell";

interface SettingsClientProps {
  backendConnected: boolean;
  originConfigured: boolean;
  backendError: string | null;
  modeLabel?: "DEMO DATA" | "GENUINE FILING" | "MIXED";
}

function subscribeStorage(callback: () => void) {
  window.addEventListener("storage", callback);
  window.addEventListener("sentra-prefs", callback);
  return () => {
    window.removeEventListener("storage", callback);
    window.removeEventListener("sentra-prefs", callback);
  };
}

function readPref(key: string, fallback: string): string {
  try {
    return localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}

export function SettingsClient({
  backendConnected,
  originConfigured,
  backendError,
  modeLabel = "DEMO DATA",
}: SettingsClientProps) {
  const initialTheme = useSyncExternalStore(
    subscribeStorage,
    () => readPref("sentra-theme", "dark"),
    () => "dark",
  );
  const initialMode = useSyncExternalStore(
    subscribeStorage,
    () => readPref("sentra-reading-mode", "standard"),
    () => "standard",
  );
  const initialLang = useSyncExternalStore(
    subscribeStorage,
    () => readPref("sentra-language", "en"),
    () => "en",
  );

  const [theme, setTheme] = useState<string | null>(null);
  const [readingMode, setReadingMode] = useState<string | null>(null);
  const [language, setLanguage] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState<{ text: string; isError: boolean } | null>(null);

  const currentTheme = theme ?? initialTheme;
  const currentMode = readingMode ?? initialMode;
  const currentLang = language ?? initialLang;

  function applyResolvedTheme(selected: string) {
    const resolved =
      selected === "system"
        ? window.matchMedia("(prefers-color-scheme: light)").matches
          ? "light"
          : "dark"
        : selected;
    document.documentElement.dataset.theme = resolved;
  }

  function savePreferences(e: React.FormEvent) {
    e.preventDefault();
    try {
      localStorage.setItem("sentra-theme", currentTheme);
      localStorage.setItem("sentra-reading-mode", currentMode);
      localStorage.setItem("sentra-language", currentLang);
      applyResolvedTheme(currentTheme);
      window.dispatchEvent(new Event("sentra-prefs"));
      setSavedNotice({ text: "Preferences saved in local browser storage.", isError: false });
    } catch {
      setSavedNotice({ text: "Could not persist preferences to browser storage.", isError: true });
    }
  }

  function resetDefaults() {
    setTheme("system");
    setReadingMode("plain");
    setLanguage("en");
    try {
      localStorage.setItem("sentra-theme", "system");
      localStorage.setItem("sentra-reading-mode", "plain");
      localStorage.setItem("sentra-language", "en");
      applyResolvedTheme("system");
      window.dispatchEvent(new Event("sentra-prefs"));
      setSavedNotice({
        text: "Restored default settings (system theme, plain-language English).",
        isError: false,
      });
    } catch {
      setSavedNotice({ text: "Could not reset browser storage.", isError: true });
    }
  }

  return (
    <WorkspaceShell
      currentRoute="/settings"
      routeLabel="Settings"
      modeLabel={modeLabel}
      backendLabel={backendConnected ? "Live API connected" : "Backend offline"}
      skipLabel="Skip to Settings"
    >
      <div id="main-content" tabIndex={-1} className="page-body">
        <header className="page-header">
          <div>
            <p className="kicker">Presentation & connection status</p>
            <h1>Workspace Settings</h1>
            <p className="muted">
              Choose visual theme, default reading mode, and explanation language. Changing presentation preserves identical figures, qualifiers, versions, and citations.
            </p>
          </div>
        </header>

        <div className="panel-grid">
          <section className="card" aria-label="Presentation preferences">
            <h2>Reading & display preferences</h2>
            <form onSubmit={savePreferences} style={{ display: "grid", gap: 14, marginTop: 12 }}>
              <label style={{ display: "grid", gap: 5, fontSize: 13, color: "var(--muted)" }}>
                Color theme
                <select
                  value={currentTheme}
                  onChange={(e) => setTheme(e.target.value)}
                >
                  <option value="system">System preference</option>
                  <option value="dark">Dark (canvas #0B0F14)</option>
                  <option value="light">Light (canvas #F8FAFC)</option>
                </select>
              </label>
              <label style={{ display: "grid", gap: 5, fontSize: 13, color: "var(--muted)" }}>
                Default reading mode
                <select
                  value={currentMode}
                  onChange={(e) => setReadingMode(e.target.value)}
                >
                  <option value="standard">Standard</option>
                  <option value="plain">Plain language (expands accounting terms)</option>
                  <option value="detailed">Detailed IDs (shows claim/receipt/run IDs)</option>
                </select>
              </label>
              <label style={{ display: "grid", gap: 5, fontSize: 13, color: "var(--muted)" }}>
                Explanation language
                <select
                  value={currentLang}
                  onChange={(e) => setLanguage(e.target.value)}
                >
                  <option value="en">English</option>
                  <option value="ta" lang="ta">
                    தமிழ் (Tamil glossary &amp; summaries with English fallback)
                  </option>
                </select>
              </label>
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                <button type="submit" className="apply">
                  Save preferences
                </button>
                <button
                  type="button"
                  className="secondary-btn"
                  onClick={resetDefaults}
                >
                  Reset defaults
                </button>
              </div>
              {savedNotice && (
                <p
                  className={savedNotice.isError ? "alert-box error" : "supported"}
                  role={savedNotice.isError ? "alert" : "status"}
                >
                  {savedNotice.text}
                </p>
              )}
            </form>
          </section>

          <section className="card" aria-label="Backend connection diagnostics">
            <h2>API & deployment connection</h2>
            <dl className="meta">
              <div>
                <dt>Backend reachability</dt>
                <dd className={backendConnected ? "supported" : "rejected"}>
                  {backendConnected ? "Connected" : "Unreachable"}
                </dd>
              </div>
              <div>
                <dt>SENTRA_API_ORIGIN</dt>
                <dd>{originConfigured ? "Configured on server" : "Unset (defaulting to 127.0.0.1:8000)"}</dd>
              </div>
              <div>
                <dt>Product scope</dt>
                <dd>Educational research &amp; paper simulation only (no brokerage or advice)</dd>
              </div>
            </dl>
            {!backendConnected && backendError && (
              <div className="alert-box error" role="alert" style={{ marginTop: 12 }}>
                {backendError}
              </div>
            )}
          </section>
        </div>
      </div>
    </WorkspaceShell>
  );
}
