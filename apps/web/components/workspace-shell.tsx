"use client";

import {
  useEffect,
  useRef,
  useState,
  type MouseEvent,
  type ReactNode,
} from "react";
import {
  Activity,
  Archive,
  BookOpen,
  Building2,
  ChevronRight,
  CornerDownLeft,
  FileSearch,
  FlaskConical,
  LayoutDashboard,
  Layers2,
  Menu,
  Moon,
  PanelLeftClose,
  Radio,
  Scale,
  Search,
  Settings,
  ShieldAlert,
  Sun,
  TrendingUp,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { keepTabInDialog } from "./dialog-keyboard";

export interface ReportSectionLink {
  id: string;
  name: string;
  icon: "desk" | "finding" | "revenue" | "questions";
}

interface WorkspaceShellProps {
  currentRoute:
    | "/"
    | "/overview"
    | "/companies"
    | "/council"
    | "/evidence"
    | "/feed"
    | "/forecast"
    | "/risk"
    | "/shocklab"
    | "/vault"
    | "/bench"
    | "/settings";
  routeLabel: string;
  modeLabel?: string;
  backendLabel?: string;
  skipTarget?: string;
  skipLabel?: string;
  reportSections?: ReportSectionLink[];
  activeSection?: string;
  onNavigateSection?: (id: string) => void;
  children: ReactNode;
}

const ROUTES: {
  href: WorkspaceShellProps["currentRoute"];
  name: string;
  kind: string;
  Icon: LucideIcon;
}[] = [
  { href: "/overview", name: "Overview", kind: "Workspace home", Icon: LayoutDashboard },
  { href: "/", name: "Research Desk", kind: "Research report", Icon: BookOpen },
  { href: "/companies", name: "Companies", kind: "Issuer registry", Icon: Building2 },
  { href: "/council", name: "AI Council", kind: "Synthesis & runs", Icon: Users },
  { href: "/evidence", name: "Evidence & Graph", kind: "Facts & lineage", Icon: FileSearch },
  { href: "/feed", name: "Intelligence Feed", kind: "Events & quarantine", Icon: Radio },
  { href: "/forecast", name: "Forecast", kind: "Probability & Brier", Icon: TrendingUp },
  { href: "/risk", name: "Risk Lab", kind: "Paper portfolio", Icon: Scale },
  { href: "/shocklab", name: "ShockLab", kind: "Event submission", Icon: Activity },
  { href: "/vault", name: "Research Vault", kind: "Version history", Icon: Archive },
  { href: "/bench", name: "SentraBench", kind: "Measured evals", Icon: FlaskConical },
  { href: "/settings", name: "Settings", kind: "Presentation", Icon: Settings },
];

const QUICK_VIEWS: {
  href: string;
  name: string;
  kind: string;
  keywords: string;
}[] = [
  {
    href: "/feed?quarantinedOnly=true",
    name: "Quarantine view",
    kind: "Saved feed filter",
    keywords: "quarantine held rejected review",
  },
];

function sectionIcon(kind: ReportSectionLink["icon"]): LucideIcon {
  if (kind === "finding") return Layers2;
  if (kind === "revenue") return TrendingUp;
  if (kind === "questions") return ShieldAlert;
  return BookOpen;
}

export function WorkspaceShell({
  currentRoute,
  routeLabel,
  modeLabel = "DEMO DATA",
  backendLabel = "Local workspace",
  skipTarget = "#main-content",
  skipLabel = "Skip to main content",
  reportSections = [],
  activeSection,
  onNavigateSection,
  children,
}: WorkspaceShellProps) {
  const router = useRouter();
  const [collapsed, setCollapsed] = useState(false);
  const [query, setQuery] = useState("");
  const launcher = useRef<HTMLDialogElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  function applyTheme(stored: string) {
    const resolved =
      stored === "system"
        ? window.matchMedia("(prefers-color-scheme: light)").matches
          ? "light"
          : "dark"
        : stored || "dark";
    document.documentElement.dataset.theme = resolved;
  }

  function closeLauncher(restore = true) {
    if (launcher.current?.open) {
      launcher.current.close();
    }
    if (restore) {
      previousFocusRef.current?.focus();
    }
  }

  function showLauncher() {
    previousFocusRef.current =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;
    setQuery("");
    if (!launcher.current?.open) launcher.current?.showModal();
    launcher.current?.querySelector("input")?.focus();
  }

  useEffect(() => {
    const syncTheme = () => {
      try {
        applyTheme(localStorage.getItem("sentra-theme") || "dark");
      } catch {}
    };
    syncTheme();
    function keydown(event: KeyboardEvent) {
      if (
        (event.ctrlKey || event.metaKey) &&
        event.key.toLowerCase() === "k" &&
        !document.querySelector("dialog[open]")
      ) {
        event.preventDefault();
        showLauncher();
      }
    }
    document.addEventListener("keydown", keydown);
    window.addEventListener("storage", syncTheme);
    window.addEventListener("sentra-prefs", syncTheme);
    return () => {
      document.removeEventListener("keydown", keydown);
      window.removeEventListener("storage", syncTheme);
      window.removeEventListener("sentra-prefs", syncTheme);
    };
  }, []);

  function toggleTheme() {
    const theme =
      document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("sentra-theme", theme);
      window.dispatchEvent(new Event("sentra-prefs"));
    } catch {}
  }

  function clickSection(event: MouseEvent<HTMLAnchorElement>, id: string) {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)
      return;
    if (onNavigateSection) {
      event.preventDefault();
      onNavigateSection(id);
    }
  }

  const trimmed = query.trim().toLowerCase();
  const routeMatches = ROUTES.filter(
    (r) =>
      r.name.toLowerCase().includes(trimmed) ||
      r.kind.toLowerCase().includes(trimmed),
  );
  const quickMatches = QUICK_VIEWS.filter(
    (q) =>
      trimmed.length > 0 &&
      (q.name.toLowerCase().includes(trimmed) ||
        q.keywords.toLowerCase().includes(trimmed)),
  );
  const sectionMatches = reportSections.filter((s) =>
    s.name.toLowerCase().includes(trimmed),
  );

  return (
    <div className={`shell ${collapsed ? "rail-collapsed" : ""}`}>
      <a className="skip" href={skipTarget}>
        {skipLabel}
      </a>
      <nav aria-label="Workspace navigation" className="rail">
        <div className="rail-top">
          <span className="brand" aria-label="Sentra">
            sentra<span>.</span>
          </span>
          <button
            type="button"
            className="icon-button rail-toggle"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
            onClick={() => setCollapsed(!collapsed)}
          >
            <PanelLeftClose size={17} />
          </button>
        </div>
        <div className="rail-content">
          <p className="nav-label">Workspace</p>
          {ROUTES.map(({ href, name, Icon }) => {
            const isActive = currentRoute === href;
            return (
              <Link
                key={href}
                href={href}
                className={isActive ? "selected" : ""}
                aria-current={isActive ? "page" : undefined}
                aria-label={name}
                title={collapsed ? name : undefined}
              >
                <Icon size={17} />
                <span>{name}</span>
              </Link>
            );
          })}
          {reportSections.length > 0 && (
            <>
              <p className="nav-label outline-label">In this report</p>
              {reportSections.map((sec) => {
                const Icon = sectionIcon(sec.icon);
                const selected = activeSection === sec.id;
                return (
                  <a
                    key={sec.id}
                    href={`#${sec.id}`}
                    onClick={(event) => clickSection(event, sec.id)}
                    className={selected ? "selected" : ""}
                    aria-current={selected ? "location" : undefined}
                    aria-label={sec.name}
                    title={collapsed ? sec.name : undefined}
                  >
                    <Icon size={17} />
                    <span>{sec.name}</span>
                  </a>
                );
              })}
            </>
          )}
        </div>
        <div className="rail-bottom" title={collapsed ? backendLabel : undefined}>
          <Layers2 size={15} />
          <span>{backendLabel}</span>
        </div>
      </nav>
      <main className="main">
        <header className="toolbar">
          <button
            type="button"
            className="icon-button mobile-menu"
            aria-label="Open workspace navigation"
            onClick={showLauncher}
          >
            <Menu size={20} />
          </button>
          <div className="breadcrumb">
            <span>Workspace</span>
            <ChevronRight size={14} />
            <strong>{routeLabel}</strong>
          </div>
          <div className="toolbar-tools">
            <Link href="/shocklab" className="mobile-shocklab-link">
              ShockLab
            </Link>
            <button
              type="button"
              aria-keyshortcuts="Control+k Meta+k"
              className="search-button"
              onClick={showLauncher}
            >
              <Search size={15} />
              <span className="search-label">Search workspace</span>
              <kbd aria-hidden="true">⌘ / Ctrl K</kbd>
            </button>
            <button
              type="button"
              className="icon-button theme"
              aria-label="Switch color theme"
              title="Switch color theme"
              onClick={toggleTheme}
            >
              <Sun className="sun" size={18} />
              <Moon className="moon" size={18} />
            </button>
            <span
              className={`demo ${
                modeLabel === "GENUINE FILING"
                  ? "mode-genuine"
                  : modeLabel === "PAPER SIMULATION"
                    ? "mode-paper"
                    : ""
              }`}
            >
              <FlaskConical size={12} />
              {modeLabel}
            </span>
          </div>
        </header>
        {children}
      </main>
      <dialog
        className="command"
        onKeyDown={keepTabInDialog}
        onCancel={(event) => {
          event.preventDefault();
          closeLauncher(true);
        }}
        ref={launcher}
        aria-labelledby="search-heading"
      >
        <div className="pane-title">
          <h2 id="search-heading">Find in workspace</h2>
          <button
            type="button"
            aria-label="Close search"
            className="icon-button close"
            onClick={() => closeLauncher(true)}
          >
            <X size={18} />
          </button>
        </div>
        <input
          aria-label="Search destinations"
          placeholder="Search this report or workspace…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              if (sectionMatches[0] && onNavigateSection) {
                closeLauncher(false);
                onNavigateSection(sectionMatches[0].id);
              } else if (quickMatches[0]) {
                closeLauncher(false);
                router.push(quickMatches[0].href);
              } else if (routeMatches[0]) {
                closeLauncher(false);
                router.push(routeMatches[0].href);
              }
            } else if (e.key === "ArrowDown") {
              e.preventDefault();
              launcher.current
                ?.querySelector<HTMLElement>(".command-result")
                ?.focus();
            } else if (e.key === "ArrowUp") {
              e.preventDefault();
              const results = launcher.current?.querySelectorAll<HTMLElement>(".command-result");
              results?.[results.length - 1]?.focus();
            }
          }}
        />
        {sectionMatches.length + quickMatches.length + routeMatches.length > 0 ? (
          <>
            {sectionMatches.map((sec) => {
              const Icon = sectionIcon(sec.icon);
              return (
                <button
                  type="button"
                  className="command-result"
                  key={`sec-${sec.id}`}
                  aria-label={sec.name}
                  onClick={() => {
                    closeLauncher(false);
                    onNavigateSection?.(sec.id);
                  }}
                  onKeyDown={(e) => {
                    const sibling =
                      e.key === "ArrowDown"
                        ? e.currentTarget.nextElementSibling
                        : e.key === "ArrowUp"
                          ? e.currentTarget.previousElementSibling
                          : null;
                    if (sibling instanceof HTMLElement) {
                      e.preventDefault();
                      sibling.focus();
                    }
                  }}
                >
                  <Icon size={16} />
                  <span>
                    {sec.name}{" "}
                    <span className="muted" style={{ fontSize: 11 }}>
                      · Report section
                    </span>
                  </span>
                  <CornerDownLeft size={14} />
                </button>
              );
            })}
            {quickMatches.map((q) => (
              <Link
                className="command-result"
                key={`quick-${q.href}`}
                href={q.href}
                onClick={() => closeLauncher(false)}
                onKeyDown={(e) => {
                  const sibling =
                    e.key === "ArrowDown"
                      ? e.currentTarget.nextElementSibling
                      : e.key === "ArrowUp"
                        ? e.currentTarget.previousElementSibling
                        : null;
                  if (sibling instanceof HTMLElement) {
                    e.preventDefault();
                    sibling.focus();
                  }
                }}
              >
                <ShieldAlert size={16} />
                <span>
                  {q.name}{" "}
                  <span className="muted" style={{ fontSize: 11 }}>
                    · {q.kind}
                  </span>
                </span>
                <CornerDownLeft size={14} />
              </Link>
            ))}
            {routeMatches.map(({ href, name, kind, Icon }) => (
              <Link
                className="command-result"
                key={`route-${href}`}
                href={href}
                onClick={() => closeLauncher(false)}
                onKeyDown={(e) => {
                  const sibling =
                    e.key === "ArrowDown"
                      ? e.currentTarget.nextElementSibling
                      : e.key === "ArrowUp"
                        ? e.currentTarget.previousElementSibling
                        : null;
                  if (sibling instanceof HTMLElement) {
                    e.preventDefault();
                    sibling.focus();
                  }
                }}
              >
                <Icon size={16} />
                <span>
                  {name}{" "}
                  <span className="muted" style={{ fontSize: 11 }}>
                    · {kind}
                  </span>
                </span>
                <CornerDownLeft size={14} />
              </Link>
            ))}
          </>
        ) : (
          <p className="muted">No matching destinations.</p>
        )}
      </dialog>
    </div>
  );
}
