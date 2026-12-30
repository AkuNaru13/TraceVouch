import {
  Layers,
  CircleDashed,
  CircleCheck,
  CircleX,
  CircleHelp,
  Plus,
  Search,
  ArrowUpRight,
} from "lucide-react";

import { agentVersion, traceTitle, ruleLabel } from "../scenarios";
import ChevronDown from "lucide-react/icons/chevron-down";
import ListTree from "lucide-react/icons/list-tree";
import { useState, useEffect, useMemo } from "react";
import TraceViewer, { TraceID, type Trace } from "./TraceViewer";
import { api } from "../session";
const verdictFilters = [
  { value: "", label: "All traces", Icon: Layers },
  { value: "pass", label: "Pass", Icon: CircleCheck },
  { value: "fail", label: "Fail", Icon: CircleX },
  { value: "unknown", label: "Unknown", Icon: CircleHelp },
  { value: "unscored", label: "Unscored", Icon: CircleDashed },
];

export type Summary = Pick<Trace, "name" | "id" | "metadata"> & {
  agent_name?: string;
  step_count: number;
  result: { verdict: string } | null;
};
export type HistoryPage = {
  next_cursor: string | null;
  snapshot: string;
  items: Summary[];
  counts: Record<string, number>;
  versions: string[];
};
export type Filters = {
  q: string;
  filter: string;
  version: string;
  cursors: string[];
  selectedId?: string;
};
function Preview({
  id,
  refresh,
  initial,
}: {
  initial?: HistoryPage;
  id: string;
  refresh: (trace: Trace, result: Trace["result"]) => void;
}) {
  const [trace, setTrace] = useState<Trace>();
  const [error, fail] = useState("");
  useEffect(() => {
    let active = true;
    api("/traces/by-id/" + id + "?with_revision=true")
      .then((data) => {
        if (active) {
          fail("");
          setTrace(data);
        }
      })
      .catch((e) => {
        if (active) fail(String(e));
      });
    return () => {
      active = false;
    };
  }, [id, initial]);
  if (error) return <p role="alert">{error}</p>;
  if (!trace) return <output>Loading trace…</output>;
  return (
    <TraceViewer
      compact
      rows={[]}
      t={trace}
      open={() => {}}
      refresh={(snapshot, result) => {
        setTrace({ ...snapshot, result });
        refresh(snapshot, result);
      }}
    />
  );
}

export default function Dashboard({
  initial,
  go,
  filters,
  setFilters,
  refresh,
}: {
  initial?: HistoryPage;
  go: (path: string) => void;
  filters: Filters;
  setFilters: (next: Filters) => void;
  refresh: (trace: Trace, result: Trace["result"]) => void;
}) {
  const { q, filter, version, cursors, selectedId } = filters;
  function move(cursors: string[]) {
    setFilters({ ...filters, cursors, selectedId: undefined });
  }
  function visit(path: string, selectedId: string) {
    setFilters({ ...filters, selectedId });
    go(path + selectedId);
  }
  const cursor = cursors.at(-1);
  const query = useMemo(() => {
    if (!initial || (!q && !filter && version === "*" && !cursor)) return;
    return new URLSearchParams({
      q,
      version,
      verdict: filter,
      cursor: cursor ?? initial.snapshot + ".0",
    });
  }, [q, version, filter, cursor, initial]);
  const [response, setResponse] = useState<{
    query: URLSearchParams;
    data?: HistoryPage;
    error?: string;
  }>();
  const current = query && response?.query === query ? response : undefined;
  const pending = !!query && !current?.data;
  const queryError = current?.error;
  const page = current?.data ?? initial;
  const [error, fail] = useState("");
  const [detail, show] = useState<Trace>();
  useEffect(() => {
    let active = true;
    if (!query) return;
    const timer = setTimeout(
      () =>
        api("/dashboard/traces?" + query)
          .then((data) => {
            if (active) {
              setResponse({ query, data });
              fail("");
            }
          })
          .catch((e) => {
            if (active) setResponse({ query, error: String(e) });
          }),
      120,
    );
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [query]);
  if (!page)
    return (
      <section
        aria-label="Loading traces"
        aria-busy="true"
        className="grid gap-4 md:grid-cols-3"
      >
        {[1, 2, 3].map((i) => (
          <div
            key={i}
            className="motion-safe:animate-pulse rounded-xl h-36 bg-slate-200 dark:bg-slate-700"
          />
        ))}
      </section>
    );
  const { counts, versions } = page;
  const visible = pending ? [] : page.items;
  const total = Object.values(counts).reduce((n, x) => n + x, 0);
  const found = filter ? counts[filter] : total;
  const hasTraces = Boolean(initial?.items.length);
  const selected = version;
  const preview = visible.find((row) => row.id === selectedId) ?? visible[0];
  return (
    <>
      <section aria-label="Trace cards" className="space-y-4">
        <div className="trace-filters flex flex-wrap items-center gap-3">
          {hasTraces && (
            <>
              <section aria-label="Trace totals" className="trace-totals">
                {verdictFilters.map(({ value, label, Icon }) => (
                  <button
                    key={label}
                    aria-pressed={filter === value}
                    onClick={() => {
                      setFilters({
                        q,
                        version,
                        filter: value === filter ? "" : value,
                        cursors: [],
                      });
                    }}
                  >
                    <span className={value || "all"}>
                      <Icon size={17} />
                    </span>
                    <span>{label}</span>
                    <strong>
                      {pending ? "…" : value ? counts[value] : total}
                    </strong>
                  </button>
                ))}
              </section>{" "}
              {versions.some(Boolean) && (
                <select
                  aria-label="Agent version"
                  className="select select-sm w-full sm:w-48"
                  value={selected}
                  onChange={(event) => {
                    setFilters({
                      q,
                      filter,
                      version: event.target.value,
                      cursors: [],
                    });
                  }}
                >
                  <option value="*">All agent versions</option>
                  {versions.map((v) => (
                    <option key={v} value={v}>
                      {v ? "Version " + v : "Unversioned"}
                    </option>
                  ))}
                </select>
              )}
              <div className="trace-search lg:ml-auto">
                <Search size={17} />
                <input
                  type="search"
                  className="input w-full sm:w-auto"
                  placeholder="Search by name or ID"
                  aria-label="Search traces"
                  value={q}
                  onChange={(e) => {
                    setFilters({
                      q: e.target.value,
                      filter,
                      version,
                      cursors: [],
                    });
                  }}
                />
              </div>
              <output className="text-sm text-slate-600 lg:sr-only">
                {pending
                  ? queryError
                    ? ""
                    : "Loading traces…"
                  : `${visible.length} of ${found} ${found === 1 ? "trace" : "traces"}`}
              </output>
            </>
          )}
          <button
            aria-label="Add trace"
            className="btn btn-primary sm:ml-auto lg:ml-0"
            onClick={() => go("/import")}
          >
            <Plus size={17} />
            Add trace
          </button>
        </div>
        {filter === "unknown" && (
          <p>
            These checks couldn’t reach a verdict. Open View to inspect missing
            or masked evidence.
          </p>
        )}
        {filter === "unscored" && (
          <p>No checks yet. Choose View, then Create assertion.</p>
        )}
        <div className="trace-rows panel divide-y divide-[var(--line)] empty:hidden">
          {visible.map((t) => {
            const v = t.result?.verdict ?? "unscored";
            const Icon = verdictFilters.find((entry) => entry.value === v)?.Icon ?? CircleDashed;
            return (
              <article
                data-verdict={v}
                aria-current={preview?.id === t.id ? "true" : undefined}
                key={t.id}
                className="flex items-center flex-wrap gap-3 sm:gap-6 px-4 py-4 hover:bg-[var(--soft)] focus-within:bg-[var(--soft)]"
              >
                <div className="min-w-0 w-full sm:w-auto sm:flex-1">
                  <h2 className="!text-base wrap-anywhere">{traceTitle(t)}</h2>
                  <p className="run-meta text-sm text-slate-600 mt-1">
                    <span>
                      {t.step_count} {t.step_count === 1 ? "step" : "steps"}
                    </span>
                    {agentVersion(t) && (
                      <span className="wrap-anywhere">
                        Version {agentVersion(t)}
                      </span>
                    )}
                    {typeof t.metadata?.saved_at === "string" && (
                      <time dateTime={t.metadata.saved_at}>
                        {new Date(t.metadata.saved_at).toLocaleString(
                          undefined,
                          {
                            month: "short",
                            day: "numeric",
                            hour: "numeric",
                            minute: "2-digit",
                          },
                        )}
                      </time>
                    )}
                    {t.name && t.id !== t.name && <TraceID id={t.id} />}
                  </p>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => {
                      show(undefined);
                      api("/traces/by-id/" + t.id)
                        .then(show)
                        .catch((e) => fail(String(e)));
                    }}
                    aria-label={v + " rules for " + t.name}
                    popoverTarget={"rules-" + t.id}
                    className={"cursor-pointer badge " + v}
                  >
                    <Icon aria-hidden="true" size={15} />
                    {v} <ChevronDown size={14} aria-hidden="true" />
                  </button>
                  <div
                    id={"rules-" + t.id}
                    popover="auto"
                    className="panel pad m-auto shadow-xl max-w-[90vw] max-h-[75vh] overflow-auto wrap-anywhere"
                  >
                    <h3>Rule breakdown</h3>
                    {detail?.id !== t.id ? (
                      <p>Loading checks…</p>
                    ) : detail.result?.results.length ? (
                      <ol>
                        {detail.result.results.map((r, i) => (
                          <li className="my-3" key={i}>
                            <span className={"badge " + r.status}>
                              {r.status}
                            </span>{" "}
                            {r.evidence.path}
                            <p>
                              Expected {ruleLabel(r.evidence.path, r.expected)}{" "}
                              · Actual{" "}
                              {r.evidence.present
                                ? ruleLabel(r.evidence.path, r.actual)
                                : "missing"}
                            </p>
                          </li>
                        ))}
                      </ol>
                    ) : (
                      <p>No checks yet. Open View to add an assertion.</p>
                    )}
                    <button
                      className="btn btn-sm mt-3"
                      popoverTarget={"rules-" + t.id}
                      popoverTargetAction="hide"
                    >
                      Close
                    </button>
                  </div>
                </div>
                <div className="flex gap-2 ml-auto">
                  <button
                    className="btn btn-sm"
                    aria-label={"View " + t.name}
                    onClick={() => visit("/trace/", t.id)}
                  >
                    View <ArrowUpRight size={15} />
                  </button>
                  <button
                    className="btn btn-sm"
                    aria-label={"Timeline " + t.name}
                    onClick={() => visit("/timeline/", t.id)}
                  >
                    <ListTree size={15} aria-hidden="true" /> Timeline
                  </button>
                </div>
              </article>
            );
          })}
        </div>
        {pending && queryError && <p role="alert">{queryError}</p>}
        {error && <p role="alert">{error}</p>}
        {(cursors.length > 0 || found > 20) && (
          <nav aria-label="Trace pages" className="flex items-center gap-3">
            <button
              className="btn"
              disabled={!cursor}
              onClick={() => move(cursors.slice(0, -1))}
            >
              Previous
            </button>
            <span>
              Page {cursors.length + 1} of{" "}
              {pending ? "…" : Math.ceil(found / 20)}
            </span>
            <button
              className="btn"
              disabled={!page.next_cursor || pending}
              onClick={() =>
                page.next_cursor && move([...cursors, page.next_cursor])
              }
            >
              Next
            </button>
          </nav>
        )}
        {!pending && !visible.length && (
          <div className="py-8 border-y border-[var(--line)]">
            <h2>
              {hasTraces
                ? "No traces match your filters"
                : "Run your first test"}
            </h2>
            <p className="text-slate-600 mt-1">
              {hasTraces
                ? "Try a different name, trace ID, version or verdict."
                : "Run a sample agent test or add a JSON or CSV trace."}
            </p>
            {hasTraces && (
              <button
                className="btn btn-sm mt-3"
                onClick={() => {
                  setFilters({ q: "", filter: "", version: "*", cursors: [] });
                }}
              >
                Clear filters
              </button>
            )}
          </div>
        )}
      </section>
      {preview && (
        <Preview
          key={preview.id}
          initial={initial}
          id={preview.id}
          refresh={refresh}
        />
      )}
    </>
  );
}
