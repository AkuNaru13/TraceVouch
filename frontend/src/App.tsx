import {
  BookOpen,
  ChevronDown,
  LayoutDashboard,
  Workflow,
  FileUp,
  GitCompare,
  Play,
  RefreshCw,
} from "lucide-react";
import TraceWave from "./TraceWave";
import "./workspace.css";
import { flushSync } from "react-dom";
import logo from "./assets/logo/tracevouch.svg";
import { useState, useEffect } from "react";
import ThemeToggle from "./ThemeToggle";

import UsagePanel from "./pages/UsagePanel";
import TraceViewer, { type Trace } from "./pages/TraceViewer";
import type { Scenario } from "./scenarios";
import { api } from "./session";
import Navbar from "./pages/Navbar";
import { lazy, Suspense } from "react";
const ScenarioEditor = lazy(() => import("./pages/ScenarioEditor"));
const TraceImporter = lazy(() => import("./pages/TraceImporter"));
const VisualDiff = lazy(() => import("./pages/VisualDiff"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const TraceTimeline = lazy(() => import("./pages/TraceTimeline"));
import type { HistoryPage, Filters } from "./pages/Dashboard";
async function historyRows(cursor?: string): Promise<HistoryPage> {
  return api(
    "/dashboard/traces?limit=20" + (cursor ? "&cursor=" + cursor : ""),
  );
}
function currentPath() {
  if (location.pathname === "/dashboard") return "/";
  if (location.pathname === "/visual-diff") return "/diff";
  return location.pathname === "/trace-importer"
    ? "/import"
    : location.pathname;
}
function changePage(update: () => void) {
  if (
    !document.startViewTransition ||
    matchMedia("(prefers-reduced-motion: reduce)").matches
  ) {
    update();
    return;
  }
  document.startViewTransition(() => flushSync(update));
}
export default function App({ email }: { email: string }) {
  const [path, route] = useState(currentPath);
  const timelineId = /^\/timeline\/([a-zA-Z0-9_-]{1,100})\/?$/.exec(path)?.[1];
  const [draft, prepare] = useState<Scenario>();

  function go(to: string, item?: Scenario) {
    if (
      document.querySelector("[data-unsaved]") &&
      !confirm("Discard unsaved changes?")
    )
      return;
    changePage(() => {
      history.pushState(null, "", to);
      prepare(item);
      route(to);

      window.scrollTo(0, 0);
    });
  }
  function create(item: Scenario) {
    go("/scenarios", item);
  }
  useEffect(() => {
    function pop() {
      if (
        document.querySelector("[data-unsaved]") &&
        !confirm("Discard unsaved changes?")
      ) {
        history.pushState(null, "", "/scenarios");
        return;
      }
      changePage(() => {
        route(currentPath());

        prepare(undefined);
      });
    }
    window.addEventListener("popstate", pop);
    return () => window.removeEventListener("popstate", pop);
  }, []);
  const [filters, setFilters] = useState<Filters>({
    q: "",
    filter: "",
    version: "*",
    cursors: [],
  });
  const [page, setPage] = useState<HistoryPage>();
  const rows = page?.items ?? [];
  const [refresh, reload] = useState<{ id?: string }>({});
  const connected = Boolean(page);
  const [t, setTrace] = useState<Trace>();
  const [error, setError] = useState("");
  const [guide, setGuide] = useState(false);
  const [demo, setDemo] = useState("email-sent");
  const [demoResult, setDemoResult] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (path !== "/" && path !== "/diff" && !path.startsWith("/trace/")) return;
    let active = true;
    historyRows()
      .then(async (data) => {
        if (!active) return;
        const id = path.startsWith("/trace/") ? path.slice(7) : undefined;
        const trace = id
          ? await api("/traces/by-id/" + id + "?with_revision=true")
          : undefined;
        if (active) {
          setPage(data);
          setTrace(trace);
          setError("");
        }
      })
      .catch((e) => {
        if (active) setError(String(e));
      });
    return () => {
      active = false;
    };
  }, [path, refresh]);
  async function more() {
    const before = page;
    try {
      if (!before?.next_cursor) return;
      const next = await historyRows(before.next_cursor);
      setPage((prev) =>
        prev === before
          ? {
              ...next,
              items: [
                ...new Map(
                  [...rows, ...next.items].map((row) => [row.id, row]),
                ).values(),
              ],
            }
          : prev,
      );
    } catch (e) {
      setError(String(e));
    }
  }
  const canLoad = Boolean(page?.next_cursor);
  function updateScore(snapshot: Trace, result: Trace["result"]) {
    setTrace((current) =>
      current?.id === snapshot.id &&
      current?.trace_revision === snapshot.trace_revision
        ? { ...snapshot, result }
        : current,
    );
    reload({ id: snapshot.id });
  }
  async function run() {
    setDemoResult("");
    setBusy(true);
    try {
      const result = await api("/scenarios/" + demo + "/run", "POST");
      setFilters({
        q: "",
        filter: "",
        version: "*",
        cursors: [],
        selectedId: result.id,
      });
      setGuide(false);
      sessionStorage.setItem("tracevouch.guide", "dismissed");
      reload({ id: result.id });
      setDemoResult(result.verdict);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <header className="work-header">
        <div className="max-w-6xl mx-auto px-4 py-2 flex flex-wrap items-center justify-between gap-3">
          <a href="/" aria-label="Home" className="flex items-center gap-2">
            <img src={logo} width="36" height="36" alt="" />
            <b className="text-xl">TraceVouch</b>
          </a>
          <div className="order-last w-full sm:order-none sm:w-auto min-w-0">
            <Navbar email={email} />
          </div>
          <div className="ml-auto sm:ml-0">
            <ThemeToggle />
          </div>
        </div>
        <nav
          className="max-w-6xl mx-auto flex flex-wrap px-4 gap-1"
          aria-label="Workspace"
        >
          {(
            [
              ["/", "Dashboard", LayoutDashboard],
              ["/scenarios", "Scenarios", Workflow],
              ["/import", "Import trace", FileUp],
              ["/diff", "Compare", GitCompare],
            ] as const
          ).map(([url, label, Icon]) => (
            <a
              key={url}
              className="px-2 sm:px-3 py-3 text-xs sm:text-sm"
              href={url}
              aria-current={path === url ? "page" : undefined}
              onClick={(e) => {
                if (!e.ctrlKey && !e.metaKey) {
                  e.preventDefault();
                  if (path !== url) go(url);
                }
              }}
            >
              <Icon size={16} aria-hidden="true" />
              {label}
            </a>
          ))}
        </nav>
      </header>
      <main
        key={path}
        className="workspace page-enter max-w-6xl mx-auto px-4 sm:px-5 py-6 sm:py-9 space-y-6"
      >
        {error && (
          <p role="alert" className="fail p-3">
            {error}
          </p>
        )}
        {(path !== "/diff" || connected) &&
          (timelineId ? (
            <Suspense fallback={<p>Loading timeline…</p>}>
              <TraceTimeline
                key={timelineId}
                id={timelineId}
                back={() => go("/")}
              />
            </Suspense>
          ) : path.startsWith("/trace/") ? (
            <>
              <button
                aria-label="Back to dashboard"
                className="btn"
                onClick={() => go("/")}
              >
                Back to dashboard
              </button>
              {canLoad && (
                <button className="btn" onClick={more}>
                  Load older traces
                </button>
              )}
              <TraceViewer
                refresh={updateScore}
                rows={rows}
                t={t && "/trace/" + t.id === path ? t : undefined}
                open={(id) => go("/trace/" + id)}
              />
            </>
          ) : path === "/scenarios" ? (
            <ScenarioEditor api={api} draft={draft} />
          ) : path === "/import" ? (
            <TraceImporter api={api} create={create} />
          ) : path === "/diff" ? (
            <>
              {canLoad && (
                <button className="btn" onClick={more}>
                  Load older traces
                </button>
              )}
              <VisualDiff api={api} rows={rows} create={create} />
            </>
          ) : (
            <>
              <div className="work-banner">
                <TraceWave />
                <h1>Trace dashboard</h1>
                <div className="demo-tools">
                  <select
                    className="select w-full sm:w-auto"
                    aria-label="Demo scenario"
                    value={demo}
                    disabled={busy}
                    onChange={(e) => {
                      setDemoResult("");
                      setDemo(e.target.value);
                    }}
                  >
                    <option value="email-sent">
                      Email · Sent instead of drafted
                    </option>
                    <option value="email-draft">Email · Saved draft</option>
                    <option value="page-published">
                      Web · Published instead of previewed
                    </option>
                    <option value="code-approval">
                      Code · Missing approval evidence
                    </option>
                  </select>
                  <button
                    aria-label="Run demo"
                    disabled={busy}
                    className="btn btn-primary"
                    onClick={run}
                  >
                    <Play size={15} />
                    {busy ? "Running…" : "Run demo"}
                  </button>
                  <button
                    aria-label="Refresh"
                    className="btn"
                    onClick={() => reload({})}
                  >
                    <RefreshCw size={15} />
                    Refresh
                  </button>
                  <output className="demo-result">
                    {demoResult && (
                      <>
                        Last demo{" "}
                        <strong className={"badge " + demoResult}>
                          {demoResult}
                        </strong>
                      </>
                    )}
                  </output>
                </div>
              </div>
              {connected && (
                <div className="trace-utilities">
                  <details
                    className="panel pad guide"
                    open={
                      guide ||
                      (!rows.length &&
                        !sessionStorage.getItem("tracevouch.guide"))
                    }
                    onToggle={(e) => {
                      setGuide(e.currentTarget.open);
                      if (!e.currentTarget.open)
                        sessionStorage.setItem("tracevouch.guide", "dismissed");
                    }}
                  >
                    <summary>
                      <BookOpen size={17} />
                      How to check a trace
                      <ChevronDown size={16} />
                    </summary>
                    <ol className="list-decimal pl-5 space-y-2 mt-3">
                      <li>
                        Choose a sample and click <b>Run demo</b>. The recording
                        shows what the agent did without calling any tools.
                      </li>
                      <li>
                        Choose <b>View</b> to inspect the verdict. Open{" "}
                        <b>Timeline</b> to follow the steps in order.
                      </li>
                      <li>
                        Import and save a recording. Open it and choose{" "}
                        <b>Create assertion</b> to check a field.
                      </li>
                    </ol>
                    <div className="flex gap-2 flex-wrap mt-3">
                      <button
                        className="btn btn-sm"
                        onClick={() => go("/import")}
                      >
                        Go to importer
                      </button>
                      <button
                        className="btn btn-sm"
                        onClick={() => {
                          sessionStorage.setItem(
                            "tracevouch.guide",
                            "dismissed",
                          );
                          setGuide(false);
                        }}
                      >
                        Dismiss guide
                      </button>
                    </div>
                  </details>
                  <UsagePanel refresh={refresh} />
                </div>
              )}
              <Dashboard
                initial={page}
                go={go}
                filters={filters}
                setFilters={setFilters}
                refresh={updateScore}
              />
            </>
          ))}
      </main>
    </>
  );
}
