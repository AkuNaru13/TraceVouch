import TraceWave from "../TraceWave";
import {
  Play,
  Save,
  Copy,
  Undo2,
  Redo2,
  Download,
  Upload,
  Plus,
  FolderOpen,
  History,
  ListChecks,
  ChevronDown,
  ListOrdered,
} from "lucide-react";
import { depth } from "../depth";
import { actionLabel } from "../scenarios";
import ArrowUp from "lucide-react/icons/arrow-up";
import ArrowDown from "lucide-react/icons/arrow-down";
import GripVertical from "lucide-react/icons/grip-vertical";
import Pencil from "lucide-react/icons/pencil";
import Trash2 from "lucide-react/icons/trash-2";
import { notify } from "../notify";
import { useEffect, useState, useRef } from "react";
import { type Api, type Scenario, type Verdict, display } from "../scenarios";
type RunSummary = {
  run_id: string;
  started_at: string;
  revision: number;
  verdict: Verdict;
  matched: boolean;
};
type RunDetail = RunSummary & {
  sha256: string;
  results: {
    id: string;
    expected: Verdict;
    actual: Verdict;
    matched: boolean;
  }[];
};

function RunComparison({
  base,
  candidate,
}: {
  base: RunDetail;
  candidate: RunDetail;
}) {
  const before = new Map(
    base.results.map((step, index) => [step.id, { step, index }]),
  );
  const after = new Set(candidate.results.map((step) => step.id));
  const changes: string[] = [];
  candidate.results.forEach((step, index) => {
    const old = before.get(step.id);
    if (!old) {
      changes.push(step.id + " · Added");
      return;
    }
    if (old.index !== index)
      changes.push(
        step.id + " · Position " + (old.index + 1) + " → " + (index + 1),
      );
    if (old.step.expected !== step.expected)
      changes.push(
        step.id + " · Expected " + old.step.expected + " → " + step.expected,
      );
    if (old.step.actual !== step.actual)
      changes.push(
        step.id + " · Observed " + old.step.actual + " → " + step.actual,
      );
  });
  for (const id of before.keys())
    if (!after.has(id)) changes.push(id + " · Removed");
  return (
    <section aria-label="Baseline comparison" className="my-3 space-y-2">
      <h4 className="font-semibold">
        Baseline revision {base.revision} → Revision {candidate.revision}
      </h4>
      {base.revision !== candidate.revision && (
        <p>
          Different revisions. Review the saved steps and expectations before
          drawing conclusions.
        </p>
      )}
      {changes.length ? (
        <ul className="max-h-48 overflow-auto">
          {changes.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ul>
      ) : (
        <p>Step IDs, order and verdicts match the baseline.</p>
      )}
    </section>
  );
}

function row(): Scenario["steps"][number] {
  return {
    id: crypto.randomUUID(),
    agent_name: "",
    action: "",
    observation: "",
    expected_verdict: "unknown",
    error: null,
  };
}
function blank(): Scenario {
  return { name: "", description: "", steps: [row()] };
}
function download(data: Scenario[]) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
  );
  a.download = "scenarios.json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export default function ScenarioEditor({
  api,
  draft,
}: {
  api: Api;
  draft?: Scenario;
}) {
  const [item, set] = useState(() => draft ?? blank());
  const [saved, baseline] = useState<Scenario | undefined>(() =>
    draft ? undefined : item,
  );
  const dirty = item !== saved;
  const [past, history] = useState<Scenario[]>([]);
  const [future, next] = useState<Scenario[]>([]);
  const revisions = useRef(new Map<string, number>());
  function reviewed(id: string) {
    const revision = revisions.current.get(id);
    if (!revision)
      throw Error("Reload to review this scenario before continuing.");
    return revision;
  }
  const [items, list] = useState<Scenario[]>([]);
  const [selection, select] = useState<number>();
  const [ids, choose] = useState<string[]>([]);
  const [results, report] = useState<
    { id: string; verdict: Verdict; matched: boolean; revision: number }[]
  >([]);
  const [errors, issues] = useState<string[]>([]);
  const [info, note] = useState("");
  const [editingAction, setEditingAction] = useState<number>();
  const [moreRuns, setMoreRuns] = useState(false);
  const [runs, showRuns] = useState<RunSummary[]>();
  const [pinned, pin] = useState<RunDetail | null>(null);
  const baselinePath = "/scenarios/" + item.id + "/baseline";
  const [detail, showDetail] = useState<RunDetail>();
  async function loadRuns(offset = 0) {
    const page = await api(
      "/scenarios/" + item.id + "/runs?offset=" + offset + "&limit=21",
    );
    if (!offset) pin(await api(baselinePath));
    setMoreRuns(page.length > 20);
    const merged = [
      ...(offset ? (runs ?? []) : []),
      ...page.slice(0, 20),
    ] as RunSummary[];
    showRuns([...new Map(merged.map((r) => [r.run_id, r])).values()]);
    showDetail(undefined);
  }
  const [versions, showVersions] = useState<
    { revision: number; name: string; steps: number }[]
  >([]);
  const [preview, inspect] = useState<{
    revision: number;
    scenario: Scenario;
  }>();
  const [busy, wait] = useState(false);
  const file = useRef<HTMLInputElement>(null);
  useEffect(() => {
    let active = true;
    async function fetchPages() {
      const rows: { scenario: Scenario; revision: number }[] = [];
      let cursor = "0";
      while (active) {
        const page = await api(
          "/scenarios?with_revision=true&limit=100&cursor=" + cursor,
        );
        if (!active) break;
        rows.push(...page.items);
        const next = page.next_cursor;
        if (next === null) break;
        if (!/^[1-9][0-9]{0,18}$/.test(next) ||
            (cursor !== "0" && BigInt(next) >= BigInt(cursor))) {
          throw Error("Invalid scenario page. Reload to try again.");
        }
        cursor = next;
      }
      return rows;
    }
    fetchPages()
      .then((data: { scenario: Scenario; revision: number }[]) => {
        if (!active) return;
        for (const { scenario, revision } of data)
          revisions.current.set(scenario.id!, revision);
        list(data.map((row) => row.scenario));
      })
      .catch((e) => issues([String(e)]));
    return () => {
      active = false;
    };
  }, [api]);
  async function loadVersions(offset = 0) {
    const page = await api(
      "/scenarios/" + item.id + "/revisions?offset=" + offset,
    );
    showVersions(offset ? [...versions, ...page] : page);
    inspect(undefined);
  }
  function reset(s: Scenario) {
    showRuns(undefined);
    showVersions([]);
    inspect(undefined);
    set(s);
    baseline(s);
    history([]);
    next([]);
    issues([]);
    select(undefined);
    setEditingAction(undefined);
    note("");
  }
  function edit(s: Scenario) {
    if (!dirty || confirm("Discard unsaved changes?")) {
      reset(s);
      window.scrollTo(0, 0);
    }
  }
  function patch(p: Partial<Scenario>) {
    history([...past.slice(-99), item]);
    next([]);
    issues([]);
    note("");
    set({ ...item, ...p });
  }
  function travel(back: boolean) {
    const stack = back ? past : future;
    if (!stack.length) return;
    set(stack[stack.length - 1]);
    select(undefined);
    issues([]);
    note("");
    if (back) {
      history(past.slice(0, -1));
      next([...future, item]);
    } else {
      next(future.slice(0, -1));
      history([...past, item]);
    }
  }
  const dragging = useRef<number | null>(null);
  function move(from: number, to: number) {
    if (from === to || to < 0 || to >= item.steps.length) return;
    const steps = [...item.steps];
    steps.splice(to, 0, ...steps.splice(from, 1));
    patch({ steps });
    select(to);
  }
  function drop(index: number) {
    patch({ steps: item.steps.filter((_, j) => j !== index) });
    select(undefined);
  }
  async function perform(fn: () => Promise<unknown>) {
    if (busy) return;
    wait(true);
    issues([]);
    note("");
    try {
      await fn();
    } catch (e) {
      const message = String(e);
      issues([
        message.includes("already exists")
          ? "name: Choose a different name. A scenario already uses this one."
          : message,
      ]);
    } finally {
      wait(false);
    }
  }
  async function save() {
    const result = await api("/scenarios/validate", "POST", item);
    if (!result.valid) {
      issues(result.errors);
      return;
    }
    const response = await api(
      "/scenarios" +
        (item.id
          ? "/" + item.id + "?expected_revision=" + reviewed(item.id)
          : ""),
      item.id ? "PUT" : "POST",
      item,
    );
    const data: Scenario = item.id ? response.scenario : response;
    revisions.current.set(data.id!, item.id ? response.revision : 1);
    list((old) => [data, ...old.filter((s) => s.id !== data.id)]);
    reset(data);
    report([]);
    note("Saved " + data.name);
    return data;
  }
  async function run(s?: Scenario) {
    const target = s ?? (dirty || !item.id ? await save() : item);
    if (!target) return;
    const result = await api(
      "/scenarios/" +
        target.id +
        "/run?expected_revision=" +
        reviewed(target.id!),
      "POST",
    );
    showRuns(undefined);
    notify("Scenario complete · " + result.verdict);
    note(
      target.name +
        " · " +
        "Recorded verdict: " +
        result.verdict +
        (result.verdict === "unknown"
          ? ". No conclusive verdict for " +
            result.results
              .filter((r: { actual: string }) => r.actual === "unknown")
              .map((r: { id: string }) => r.id)
              .join(", ") +
            ". Record pass or fail in the observation or its verdict field."
          : "") +
        " · " +
        (result.matched
          ? result.verdict === "unknown"
            ? "Expected values agree, but this is not a pass."
            : "Expectations matched"
          : "Mismatch at " +
            result.results
              .filter((r: { matched: boolean }) => !r.matched)
              .map((r: { id: string }) => r.id)
              .join(", ")),
    );
  }
  async function remove(s: Scenario) {
    if (
      !confirm("Delete " + s.name + " and all revisions and runs permanently?")
    )
      return;
    await api(
      "/scenarios/" + s.id + "?expected_revision=" + reviewed(s.id!),
      "DELETE",
    );
    list(items.filter((x) => x.id !== s.id));
    choose(ids.filter((id) => id !== s.id));
    report([]);
    if (item.id === s.id) reset(blank());
    note("Scenario deleted.");
  }
  async function merge(f: File) {
    if (f.size > 1048576) throw Error("Import exceeds 1 MiB.");
    let data;
    try {
      data = JSON.parse(await f.text());
    } catch {
      throw Error("Invalid JSON file.");
    }
    if (!Array.isArray(data))
      throw Error("Expected a JSON array of scenarios.");
    const result = await api("/scenarios/import", "POST", data);
    for (const s of result.created) revisions.current.set(s.id, 1);
    list((old) => [...result.created, ...old]);
    issues(result.errors);
    note(
      "Imported " +
        result.created.length +
        " · Skipped duplicates: " +
        result.skipped,
    );
  }
  useEffect(() => {
    if (results.length)
      document
        .getElementById("batch-results")
        ?.scrollIntoView({ block: "start" });
  }, [results]);
  async function batch() {
    report([]);
    const data = await api("/scenarios/run", "POST", {
      ids,
      revisions: Object.fromEntries(ids.map((id) => [id, reviewed(id)])),
    });
    showRuns(undefined);
    report(data.results);
    notify("Batch complete · " + data.results.length + " scenarios");
  }
  useEffect(() => {
    if (!dirty) return;
    function unload(e: BeforeUnloadEvent) {
      e.preventDefault();
      e.returnValue = true;
    }
    window.addEventListener("beforeunload", unload);
    return () => window.removeEventListener("beforeunload", unload);
  }, [dirty]);
  useEffect(() => {
    function key(e: KeyboardEvent) {
      if (e.isComposing) return;
      const k = e.key.toLowerCase();
      if ((e.ctrlKey || e.metaKey) && k === "s") {
        e.preventDefault();
        void perform(save);
      }
      if (busy) return;
      if ((e.ctrlKey || e.metaKey) && (k === "z" || k === "y")) {
        e.preventDefault();
        travel(k === "z" && !e.shiftKey);
      }
      if (
        k === "delete" &&
        selection !== undefined &&
        item.steps.length > 1 &&
        !(
          e.target instanceof Element &&
          e.target.matches(
            "textarea,select,input:not([type=radio]),[contenteditable]",
          )
        )
      ) {
        e.preventDefault();
        drop(selection);
      }
    }
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  });
  function issue(path: string) {
    return errors.find((e) => e.startsWith(path + ":"))?.slice(path.length + 2);
  }
  return (
    <>
      <div className="work-banner">
        <TraceWave />
        <h1>Scenario editor</h1>
        <p>Compare each recorded step with the outcome you expected.</p>
        <button
          type="button"
          className="saved-jump lg:hidden"
          onClick={() => {
            const savedList = document.getElementById("saved-scenarios");
            savedList?.focus({ preventScroll: true });
            savedList?.scrollIntoView({ block: "start" });
          }}
        >
          <FolderOpen size={16} />
          Saved scenarios ({items.length})
        </button>
      </div>
      {dirty && (
        <p data-unsaved aria-live="polite" className="unknown p-3 rounded-lg">
          Unsaved changes ·{" "}
          {draft && !item.id
            ? "Save this draft before running."
            : "Running this scenario will save your changes."}
        </p>
      )}
      <fieldset disabled={busy} className="panel scenario-tools">
        <legend className="sr-only">Scenario toolbar</legend>
        <button
          className="btn btn-primary"
          aria-label="Run scenario"
          disabled={!!draft && !item.id}
          onClick={() => perform(() => run())}
        >
          <Play size={16} />
          Run
        </button>
        <button aria-label="Save" className="btn" onClick={() => perform(save)}>
          <Save size={16} />
          Save
        </button>
        <button className="btn" popoverTarget="more-tools">
          More actions <ChevronDown size={14} aria-hidden="true" />
        </button>
        {item.id && (
          <div className="history-controls">
            <button
              type="button"
              className="btn btn-sm"
              aria-expanded={!!versions.length}
              onClick={() => {
                if (versions.length) {
                  showVersions([]);
                  inspect(undefined);
                } else void perform(() => loadVersions());
              }}
            >
              <History size={16} aria-hidden="true" /> Revision history
            </button>
            <button
              type="button"
              className="btn btn-sm"
              aria-expanded={!!runs}
              onClick={() =>
                runs ? showRuns(undefined) : perform(() => loadRuns())
              }
            >
              <ListChecks size={16} aria-hidden="true" /> Run history
            </button>
          </div>
        )}
        <span className="editor-state">
          {dirty ? "Editing" : item.id ? "Saved" : "Draft"}
          <span>
            {item.steps.length} {item.steps.length === 1 ? "step" : "steps"}
          </span>
        </span>
        <div id="more-tools" popover="auto" className="panel pad m-auto">
          <h3>Scenario actions</h3>
          <button
            popoverTarget="more-tools"
            popoverTargetAction="hide"
            className="btn"
            onClick={() => {
              patch({ id: undefined, name: item.name + " - copy" });
              report([]);
            }}
          >
            <Copy size={16} />
            <span>
              Duplicate<span className="tool-detail"> scenario</span>
            </span>
          </button>
          <button
            popoverTarget="more-tools"
            popoverTargetAction="hide"
            aria-label="Undo"
            className="btn btn-ghost"
            disabled={!past.length}
            onClick={() => travel(true)}
          >
            <Undo2 size={16} />
            Undo
          </button>
          <button
            popoverTarget="more-tools"
            popoverTargetAction="hide"
            aria-label="Redo"
            className="btn btn-ghost"
            disabled={!future.length}
            onClick={() => travel(false)}
          >
            <Redo2 size={16} />
            Redo
          </button>
          <button
            popoverTarget="more-tools"
            popoverTargetAction="hide"
            aria-label="Export JSON"
            className="btn"
            disabled={!item.id || dirty}
            title="Save before exporting"
            onClick={() => download([item])}
          >
            <Download size={16} />
            <span>
              Export<span className="tool-detail"> JSON</span>
            </span>
          </button>
          <button
            popoverTarget="more-tools"
            popoverTargetAction="hide"
            aria-label="Import JSON"
            className="btn"
            onClick={() => file.current?.click()}
          >
            <Upload size={16} />
            <span>
              Import<span className="tool-detail"> JSON</span>
            </span>
          </button>
          <input
            hidden
            ref={file}
            aria-label="Scenario JSON file"
            type="file"
            accept=".json"
            onChange={(e) => {
              const f = e.target.files?.[0];
              e.target.value = "";
              if (f) void perform(() => merge(f));
            }}
          />
          <button
            popoverTarget="more-tools"
            popoverTargetAction="hide"
            aria-label="Delete"
            className="btn text-rose-800 md:ml-auto"
            disabled={!item.id}
            onClick={() => perform(() => remove(item))}
          >
            <Trash2 size={16} />
            Delete
          </button>
          <p>
            Ctrl/⌘ + S saves · Ctrl/⌘ + Z undoes · Ctrl/⌘ + Shift + Z redoes
          </p>
          <p>Delete removes the selected row outside text fields.</p>
          <button
            popoverTarget="more-tools"
            popoverTargetAction="hide"
            className="btn btn-sm"
          >
            Close
          </button>
        </div>
      </fieldset>
      {item.id && (runs || versions.length > 0) && (
        <fieldset disabled={busy} className="panel history-panel p-4 space-y-3">
          {runs && (
            <section aria-label="Saved runs" className="space-y-3">
              {!runs.length ? (
                <p>No saved runs yet. Run the scenario to record a result.</p>
              ) : (
                <>
                  <p>
                    Newest first. Select a run to inspect its recorded verdicts.
                  </p>
                  {pinned && (
                    <div className="flex flex-wrap items-center gap-3">
                      <b>
                        Baseline · Revision {pinned.revision} ·{" "}
                        {pinned.run_id.slice(0, 8)}
                      </b>
                      <button
                        type="button"
                        className="btn btn-sm"
                        onClick={() =>
                          perform(async () => {
                            await api(
                              baselinePath +
                                "?run_id=" +
                                encodeURIComponent(pinned.run_id),
                              "DELETE",
                            );
                            pin(null);
                          })
                        }
                      >
                        Clear baseline
                      </button>
                    </div>
                  )}
                  <p className="text-sm">
                    Only passing runs that match every expectation can be
                    baselines.
                  </p>
                  <div className="max-h-72 overflow-auto">
                    {runs.map((r) => (
                      <button
                        type="button"
                        key={r.run_id}
                        aria-pressed={detail?.run_id === r.run_id}
                        className="flex flex-wrap items-center gap-2 text-left w-full p-3 border-b border-slate-200 aria-pressed:bg-[var(--soft)]"
                        onClick={() =>
                          perform(async () =>
                            showDetail(
                              await api(
                                "/scenarios/" + item.id + "/runs/" + r.run_id,
                              ),
                            ),
                          )
                        }
                      >
                        <span className={"badge " + r.verdict}>
                          {r.verdict}
                        </span>
                        <b>Revision {r.revision}</b>
                        {pinned?.run_id === r.run_id && <span>Baseline</span>}
                        <time dateTime={r.started_at}>
                          {new Date(r.started_at).toLocaleString()}
                        </time>
                        <span>
                          {r.matched ? "Expectations matched" : "Mismatch"}
                        </span>
                      </button>
                    ))}
                  </div>
                  {moreRuns && (
                    <button
                      className="btn btn-sm"
                      onClick={() => perform(() => loadRuns(runs.length))}
                    >
                      Older runs
                    </button>
                  )}
                  {detail && (
                    <div aria-live="polite" className="wrap-anywhere">
                      <h3>
                        Revision {detail.revision} · Run{" "}
                        {detail.run_id.slice(0, 8)}
                      </h3>
                      {pinned && pinned.run_id !== detail.run_id && (
                        <RunComparison base={pinned} candidate={detail} />
                      )}
                      {detail.verdict === "pass" &&
                        detail.matched &&
                        pinned?.run_id !== detail.run_id && (
                          <button
                            type="button"
                            className="btn btn-sm my-2"
                            onClick={() =>
                              perform(async () => {
                                pin(
                                  await api(baselinePath, "PUT", {
                                    run_id: detail.run_id,
                                    previous: pinned?.run_id ?? null,
                                  }),
                                );
                              })
                            }
                          >
                            {pinned ? "Replace baseline" : "Set as baseline"}
                          </button>
                        )}
                      <ol className="max-h-60 overflow-auto">
                        {detail.results.map((step, i) => (
                          <li key={step.id} className="py-2">
                            Step {i + 1} · {step.id} · Expected {step.expected}{" "}
                            · Observed {step.actual}
                            {!step.matched && <b> · Mismatch</b>}
                          </li>
                        ))}
                      </ol>
                    </div>
                  )}
                </>
              )}
            </section>
          )}
          {!!versions.length && (
            <>
              <p>
                Current revision {versions[0].revision}. Preview or run a saved
                copy without changing the editor.
              </p>
              <label className="block">
                Saved revision
                <select
                  className="select w-full"
                  value={preview?.revision ?? ""}
                  onChange={(event) => {
                    const number = event.target.value;
                    if (!number) return inspect(undefined);
                    void perform(async () =>
                      inspect(
                        await api(
                          "/scenarios/" + item.id + "/revisions/" + number,
                        ),
                      ),
                    );
                  }}
                >
                  <option value="">Choose a revision</option>
                  {versions.map((v) => (
                    <option key={v.revision} value={v.revision}>
                      #{v.revision} · {v.name} · {v.steps} steps
                    </option>
                  ))}
                </select>
              </label>
              {versions.at(-1)?.revision !== 1 && (
                <button
                  className="btn btn-sm"
                  onClick={() => perform(() => loadVersions(versions.length))}
                >
                  Load older revisions
                </button>
              )}
              {preview && (
                <>
                  <pre className="max-h-60 overflow-auto whitespace-pre-wrap wrap-anywhere">
                    {JSON.stringify(preview.scenario, null, 2)}
                  </pre>
                  <div className="flex flex-wrap gap-2">
                    <button
                      className="btn btn-sm"
                      onClick={() =>
                        perform(async () => {
                          const result = await api(
                            "/scenarios/" +
                              item.id +
                              "/revisions/" +
                              preview.revision +
                              "/run",
                            "POST",
                          );
                          showRuns(undefined);
                          note(
                            "Revision " +
                              result.revision +
                              " · " +
                              result.verdict +
                              (result.matched
                                ? " · Expectations matched"
                                : " · Expectations differed"),
                          );
                        })
                      }
                    >
                      Run revision
                    </button>
                    <button
                      className="btn btn-sm"
                      disabled={
                        dirty || preview.revision === versions[0].revision
                      }
                      onClick={() => {
                        patch(preview.scenario);
                        select(undefined);
                        setEditingAction(undefined);
                        note(
                          "Loaded revision " +
                            preview.revision +
                            ". Save to create a new revision or undo to cancel.",
                        );
                      }}
                    >
                      Load into editor
                    </button>
                  </div>
                  {dirty && (
                    <p>Save or undo your edits before loading a revision.</p>
                  )}
                </>
              )}
            </>
          )}
        </fieldset>
      )}
      {errors.length > 0 && (
        <p
          role="alert"
          className="fail p-3 whitespace-pre-wrap max-h-44 overflow-auto"
        >
          {errors.join("\n")}
        </p>
      )}
      <output className="block break-words empty:hidden">{info}</output>
      {!!results.length && (
        <section id="batch-results" className="panel pad">
          <h2>Batch results · {results.length}</h2>
          <table className="table">
            <thead>
              <tr>
                <th>Scenario</th>
                <th>Recorded verdict</th>
                <th>Expectations</th>
              </tr>
            </thead>
            <tbody>
              {results.map((r) => (
                <tr key={r.id}>
                  <td>
                    {items.find((s) => s.id === r.id)?.name} · Rev {r.revision}
                  </td>
                  <td>
                    <span className={"badge " + r.verdict}>{r.verdict}</span>
                  </td>
                  <td>{r.matched ? "Matched" : "Mismatch"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
      <div className="case-layout grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px] items-start">
        <form
          noValidate
          className="panel pad"
          onSubmit={(e) => {
            e.preventDefault();
            void perform(save);
          }}
        >
          <fieldset disabled={busy} className="space-y-4 min-w-0">
            <div className="flex justify-between">
              <h2>Scenario details</h2>
              <button
                aria-label="New scenario"
                type="button"
                className="btn btn-sm"
                onClick={() => edit(blank())}
              >
                <Plus size={15} />
                New scenario
              </button>
            </div>
            <label>
              Scenario name
              <input
                required
                className="input transition animate-fade-in"
                aria-invalid={!!issue("name")}
                aria-describedby={issue("name") ? "name-error" : undefined}
                placeholder="e.g. Draft without sending"
                value={item.name}
                onChange={(e) => patch({ name: e.target.value })}
              />
              {issue("name") && <small id="name-error">{issue("name")}</small>}
            </label>
            <label>
              Description (optional)
              <textarea
                className="textarea transition animate-fade-in"
                placeholder="What should this test catch?"
                value={item.description}
                onChange={(e) => patch({ description: e.target.value })}
              />
            </label>
            <h2>
              <ListOrdered size={19} />
              Steps · {item.steps.length}
            </h2>
            <p className="text-sm text-slate-600">
              Enter the recorded result under Observation. Click Run to compare
              it with the expected verdict without calling any tools.
            </p>
            {item.steps.map((s, i) => {
              function change(key: string, v: string) {
                patch({
                  steps: item.steps.map((x, j) =>
                    j === i ? { ...x, [key]: v } : x,
                  ),
                });
              }
              return (
                <div
                  key={i}
                  onDragOver={(e) => {
                    if (dragging.current !== null) e.preventDefault();
                  }}
                  onDrop={(e) => {
                    e.preventDefault();
                    if (dragging.current !== null) move(dragging.current, i);
                    dragging.current = null;
                  }}
                >
                  <fieldset
                    data-depth
                    {...depth(1.6)}
                    className="rounded-xl bg-slate-50 border border-slate-200 p-4 grid gap-3 sm:grid-cols-2 min-w-0"
                  >
                    <legend className="font-semibold">
                      Step {i + 1}
                      {typeof s.action === "string" &&
                        s.action.trim() &&
                        ` · ${actionLabel(s.action)}`}
                    </legend>
                    <div className="sm:col-span-2 flex flex-wrap gap-2 items-center">
                      <span
                        draggable
                        onDragStart={(e) => {
                          dragging.current = i;
                          e.dataTransfer.setData("text/plain", String(i));
                        }}
                        onDragEnd={() => (dragging.current = null)}
                        className="cursor-grab"
                      >
                        <GripVertical
                          size={16}
                          className="inline"
                          aria-hidden
                        />{" "}
                        Drag step
                      </span>
                      {[-1, 1].map((n) => (
                        <button
                          key={n}
                          className="btn btn-sm"
                          type="button"
                          aria-label={
                            "Move step " + (i + 1) + (n < 0 ? " up" : " down")
                          }
                          disabled={!item.steps[i + n]}
                          onClick={() => move(i, i + n)}
                        >
                          {n < 0 ? (
                            <ArrowUp size={16} />
                          ) : (
                            <ArrowDown size={16} />
                          )}
                        </button>
                      ))}
                      <label className="ml-auto !flex items-center">
                        <input
                          type="radio"
                          name="active"
                          className="radio !w-4 h-4"
                          checked={selection === i}
                          onChange={() => select(i)}
                        />
                        Select row {i + 1}
                      </label>
                    </div>
                    {(["id", "agent_name"] as const).map((k) => {
                      const error =
                        issue("steps." + i + "." + k) ??
                        (k === "id" ? issue("steps") : undefined);
                      return (
                        <label key={k}>
                          {k === "id" ? "Step ID" : "Agent name"}
                          <input
                            className="input transition animate-fade-in"
                            required
                            aria-invalid={!!error}
                            aria-describedby={
                              error ? "error-" + i + k : undefined
                            }
                            value={s[k]}
                            onChange={(e) => change(k, e.target.value)}
                          />
                          {error && (
                            <small id={"error-" + i + k}>{error}</small>
                          )}
                        </label>
                      );
                    })}
                    {(["action", "observation"] as const).map((k) => (
                      <label key={k}>
                        {k === "action" ? "Action" : "Observation"}
                        <textarea
                          aria-label={k === "action" ? "Action" : "Observation"}
                          className="textarea transition animate-fade-in"
                          value={
                            k === "action" && editingAction !== i
                              ? actionLabel(s[k])
                              : display(s[k])
                          }
                          onFocus={() => {
                            if (k === "action") setEditingAction(i);
                          }}
                          onBlur={() => setEditingAction(undefined)}
                          onChange={(e) => change(k, e.target.value)}
                        />
                        <small className="text-slate-600">
                          {(k === "action"
                            ? actionLabel(s[k])
                            : display(s[k])
                          ).match(/\S+/g)?.length ?? 0}{" "}
                          words
                        </small>
                      </label>
                    ))}
                    {s.error && (
                      <p className="fail sm:col-span-2">
                        Recorded error: {s.error}
                      </p>
                    )}
                    <label>
                      Expected verdict
                      <select
                        className="select transition animate-fade-in"
                        value={s.expected_verdict}
                        onChange={(e) =>
                          change("expected_verdict", e.target.value)
                        }
                      >
                        {["pass", "fail", "unknown"].map((v) => (
                          <option key={v}>{v}</option>
                        ))}
                      </select>
                    </label>
                    <button
                      aria-label={"Remove row " + (i + 1)}
                      type="button"
                      disabled={item.steps.length === 1}
                      className="btn btn-ghost self-end justify-self-end"
                      onClick={() => drop(i)}
                    >
                      Remove row
                    </button>
                  </fieldset>
                </div>
              );
            })}
            <div className="flex justify-between gap-2 flex-wrap">
              <button
                aria-label="Add row"
                type="button"
                className="btn"
                onClick={() => patch({ steps: [...item.steps, row()] })}
              >
                + Add row
              </button>
              <button aria-label="Save scenario" className="btn btn-primary">
                Save scenario
              </button>
            </div>
          </fieldset>
        </form>
        <aside className="scenario-library space-y-3 lg:sticky lg:top-5">
          <h2 id="saved-scenarios" tabIndex={-1}>
            <FolderOpen size={19} />
            Saved scenarios · {items.length}
          </h2>
          {items.length > 0 && (
            <div className="flex gap-2 flex-wrap">
              <button
                aria-label={"Batch Run (" + ids.length + ")"}
                disabled={busy || !ids.length}
                className="btn btn-sm btn-primary"
                onClick={() => perform(batch)}
              >
                <Play size={14} />
                Batch Run ({ids.length})
              </button>
              <button
                aria-label="Export selected as JSON"
                disabled={busy || !ids.length}
                className="btn btn-sm"
                onClick={() =>
                  download(items.filter((s) => ids.includes(s.id!)))
                }
              >
                <Download size={14} />
                Export selected as JSON
              </button>
            </div>
          )}
          {!items.length && (
            <p className="saved-empty">
              Save a scenario to run it again later.
            </p>
          )}
          {items.map((s) => (
            <article
              className="panel saved-case p-4 space-y-2"
              aria-current={item.id === s.id ? "true" : undefined}
              key={s.id}
            >
              <label className="!flex items-center wrap-anywhere">
                <input
                  type="checkbox"
                  className="checkbox !w-5 h-5"
                  disabled={busy}
                  checked={ids.includes(s.id!)}
                  onChange={(e) => {
                    choose(
                      e.target.checked
                        ? [...ids, s.id!]
                        : ids.filter((id) => id !== s.id),
                    );
                    report([]);
                  }}
                />
                {s.name}
              </label>
              <p className="text-sm">
                {s.steps.length} {s.steps.length === 1 ? "step" : "steps"}
              </p>
              <div className="flex gap-2 flex-wrap">
                <button
                  aria-label={"Run " + s.name}
                  disabled={busy}
                  className="btn btn-sm btn-primary"
                  onClick={() => perform(() => run(s))}
                >
                  Run
                </button>
                <button
                  aria-label={"Edit " + s.name}
                  disabled={busy}
                  className="btn btn-sm"
                  onClick={() => edit(s)}
                >
                  <Pencil size={14} /> Edit
                </button>
                <button
                  aria-label={"Delete " + s.name}
                  disabled={busy}
                  className="btn btn-sm text-rose-800"
                  onClick={() => perform(() => remove(s))}
                >
                  <Trash2 size={14} /> Delete
                </button>
              </div>
            </article>
          ))}
        </aside>
      </div>
    </>
  );
}
