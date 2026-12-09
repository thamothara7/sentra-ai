"use client";

import {
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type MouseEvent,
} from "react";
import {
  AlignLeft,
  ArrowRight,
  BookOpen,
  ChartNoAxesColumn,
  ChevronRight,
  CornerDownLeft,
  FileQuestion,
  FlaskConical,
  Layers2,
  Menu,
  Moon,
  PanelLeftClose,
  Search,
  Sun,
  X,
} from "lucide-react";
import Link from "next/link";
import { keepTabInDialog } from "./dialog-keyboard";
import { Evidence } from "./evidence";
import { Report, SourceOverview } from "./report";
import type { ResearchReport } from "@/lib/research";

interface DeskProps {
  companies: readonly { id: string; name: string }[];
  company: string;
  date: string;
  report: ResearchReport | null;
  error: string | null;
}

const compactQuery = "(max-width: 1023px)";
function subscribeCompact(notify: () => void) {
  const media = window.matchMedia(compactQuery);
  media.addEventListener("change", notify);
  return () => media.removeEventListener("change", notify);
}

const sections = [
  { id: "desk", name: "Research Desk", Icon: BookOpen },
  { id: "finding", name: "Revenue growth", Icon: AlignLeft },
  { id: "annual-revenue", name: "Annual revenue", Icon: ChartNoAxesColumn },
  { id: "questions", name: "Open question", Icon: FileQuestion },
];

export function ResearchDesk({
  companies,
  company,
  date,
  report,
  error,
}: DeskProps) {
  const [inspecting, setInspecting] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState("desk");
  const compact = useSyncExternalStore(
    subscribeCompact,
    () => window.matchMedia(compactQuery).matches,
    () => false,
  );
  const launcher = useRef<HTMLDialogElement>(null);
  const triggerId = useRef("finding-citation");
  const available = sections.filter(
    (s) =>
      s.id === "desk" ||
      (report &&
        (s.id !== "annual-revenue" || report.revenue.status === "supported")),
  );
  const matches = available.filter((s) =>
    s.name.toLowerCase().includes(query.trim().toLowerCase()),
  );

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
    const syncHash = () => setActive(window.location.hash.slice(1) || "desk");
    syncHash();
    window.addEventListener("hashchange", syncHash);
    document.addEventListener("keydown", keydown);
    return () => {
      window.removeEventListener("hashchange", syncHash);
      document.removeEventListener("keydown", keydown);
    };
  }, []);

  function toggleTheme() {
    const theme =
      document.documentElement.dataset.theme === "light" ? "dark" : "light";
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem("sentra-theme", theme);
    } catch {}
  }

  function navigate(id: string) {
    launcher.current?.close();
    if (window.location.hash !== "#" + id)
      window.history.pushState(null, "", "#" + id);
    document.getElementById(id)?.scrollIntoView();
    document.getElementById(id)?.focus();
    setActive(id);
  }

  function openInspector(id: string) {
    triggerId.current = id;
    if (inspecting) document.getElementById("inspector-heading")?.focus();
    setInspecting(true);
  }

  function closeInspector() {
    setInspecting(false);
    requestAnimationFrame(() => {
      const button = document.getElementById(triggerId.current);
      const target = button?.getClientRects().length
        ? button
        : document.getElementById("finding-citation");
      target?.focus();
    });
  }

  function clickSection(event: MouseEvent<HTMLAnchorElement>, id: string) {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)
      return;
    event.preventDefault();
    navigate(id);
  }

  return (
    <div className={`shell ${collapsed ? "rail-collapsed" : ""}`}>
      <a className="skip" href="#desk">
        Skip to Research Desk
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
          {available.map(({ id, name, Icon }, index) => (
            <div key={id}>
              {index === 1 && (
                <p className="nav-label outline-label">In this report</p>
              )}
              <a
                href={`#${id}`}
                onClick={(event) => clickSection(event, id)}
                className={active === id ? "selected" : ""}
                aria-current={active === id ? "location" : undefined}
                aria-label={name}
                title={collapsed ? name : undefined}
              >
                <Icon size={17} />
                <span>{name}</span>
              </a>
            </div>
          ))}
        </div>
        <div className="rail-bottom">
          <Layers2 size={15} />
          <span>Demo workspace</span>
        </div>
      </nav>
      <main className="main">
        <header className="toolbar">
          <button
            className="icon-button mobile-menu"
            aria-label="Open workspace navigation"
            onClick={showLauncher}
          >
            <Menu size={20} />
          </button>
          <div className="breadcrumb">
            <span>Workspace</span>
            <ChevronRight size={14} />
            <strong>Research Desk</strong>
          </div>
          <div className="toolbar-tools">
            <button
              aria-keyshortcuts="Control+k Meta+k"
              className="search-button"
              onClick={showLauncher}
            >
              <Search size={15} />
              <span className="search-label">Search workspace</span>
              <kbd aria-hidden="true">⌘ / Ctrl K</kbd>
            </button>
            <button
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
              DEMO DATA
            </span>
          </div>
        </header>
        <div id="desk" tabIndex={-1}>
          <form action="/" method="get" className="selection">
            <div className="field">
              <label htmlFor="company">Company</label>
              <select id="company" name="company" defaultValue={company}>
                {companies.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="as-of">As-of date</label>
              <input
                id="as-of"
                type="date"
                name="date"
                required
                defaultValue={date}
              />
            </div>
            <button className="apply" type="submit">
              Open report <ArrowRight size={15} />
            </button>
          </form>
          {report ? (
            <div className="reading-layout">
              <Report
                report={report}
                date={date}
                onInspect={() => openInspector("finding-citation")}
              />
              {inspecting ? (
                <Evidence
                  modal={compact}
                  report={report}
                  onClose={closeInspector}
                />
              ) : (
                <SourceOverview
                  report={report}
                  onInspect={() => openInspector("source-citation")}
                />
              )}
            </div>
          ) : (
            <section className="empty-report">
              <BookOpen size={24} />
              <h1>
                {error ? "Check report selection" : "No report at this cutoff"}
              </h1>
              <p className="muted">
                {error ||
                  "This workspace had no eligible report for the selected company by the end of this date in India."}
              </p>
              <Link className="text-action" href="/">
                Open default demo report <ArrowRight size={15} />
              </Link>
            </section>
          )}
        </div>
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
            aria-label="Close search"
            className="icon-button close"
            onClick={() => launcher.current?.close()}
          >
            <X size={18} />
          </button>
        </div>
        <input
          aria-label="Search destinations"
          placeholder="Search this report…"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && matches[0]) navigate(matches[0].id);
            if (e.key === "ArrowDown")
              launcher.current
                ?.querySelector<HTMLButtonElement>(".command-result")
                ?.focus();
          }}
        />
        {matches.length ? (
          matches.map(({ id, name, Icon }) => (
            <button
              className="command-result"
              key={id}
              onClick={() => navigate(id)}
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
            </button>
          ))
        ) : (
          <p className="muted">No matching destinations.</p>
        )}
      </dialog>
    </div>
  );
}
