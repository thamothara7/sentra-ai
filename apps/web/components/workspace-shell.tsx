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
  Icon: LucideIcon;
}[] = [
  { href: "/overview", name: "Overview", Icon: LayoutDashboard },
  { href: "/", name: "Research Desk", Icon: BookOpen },
  { href: "/companies", name: "Companies", Icon: Building2 },
  { href: "/council", name: "AI Council", Icon: Users },
  { href: "/evidence", name: "Evidence & Graph", Icon: FileSearch },
  { href: "/feed", name: "Intelligence Feed", Icon: Radio },
  { href: "/forecast", name: "Forecast", Icon: TrendingUp },
  { href: "/risk", name: "Risk Lab", Icon: Scale },
  { href: "/shocklab", name: "ShockLab", Icon: Activity },
  { href: "/bench", name: "SentraBench", Icon: FlaskConical },
  { href: "/settings", name: "Settings", Icon: Settings },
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
  const [collapsed, setCollapsed] = useState(false);
  const [query, setQuery] = useState("");
  const launcher = useRef<HTMLDialogElement>(null);

  function showLauncher() {
    setQuery("");
    if (!launcher.current?.open) launcher.current?.showModal();
    launcher.current?.querySelector("input")?.focus();
  }

  useEffect(() => {
    try {
      document.documentElement.dataset.theme =
        localStorage.getItem("sentra-theme") || "dark";
    } catch {}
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
    return () => document.removeEventListener("keydown", keydown);
  }, []);

  function toggleTheme() {
    const theme =
      document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("sentra-theme", theme);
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
  const routeMatches = ROUTES.filter((r) =>
    r.name.toLowerCase().includes(trimmed),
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
        <div className="rail-bottom">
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
            <span className="demo">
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
        ref={launcher}
        aria-labelledby="search-heading"
      >
        <div className="pane-title">
          <h2 id="search-heading">Find in workspace</h2>
          <button
            type="button"
            aria-label="Close search"
            className="icon-button close"
            onClick={() => launcher.current?.close()}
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
              if (sectionMatches[0] && onNavigateSection) {
                launcher.current?.close();
                onNavigateSection(sectionMatches[0].id);
              } else if (routeMatches[0]) {
                launcher.current?.close();
                window.location.href = routeMatches[0].href;
              }
            }
            if (e.key === "ArrowDown") {
              launcher.current
                ?.querySelector<HTMLElement>(".command-result")
                ?.focus();
            }
          }}
        />
        {sectionMatches.length + routeMatches.length > 0 ? (
          <>
            {sectionMatches.map((sec) => {
              const Icon = sectionIcon(sec.icon);
              return (
                <button
                  type="button"
                  className="command-result"
                  key={`sec-${sec.id}`}
                  onClick={() => {
                    launcher.current?.close();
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
                  {sec.name}
                  <CornerDownLeft size={14} />
                </button>
              );
            })}
            {routeMatches.map(({ href, name, Icon }) => (
              <Link
                className="command-result"
                key={`route-${href}`}
                href={href}
                onClick={() => launcher.current?.close()}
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
                {name}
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
