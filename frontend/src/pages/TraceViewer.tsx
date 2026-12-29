import { api } from "../session";
import type { Summary } from "./Dashboard";
import CaptureSummary from "./CaptureSummary";
import { agentVersion, actionLabel, ruleLabel, traceTitle } from "../scenarios";
import { Copy, Check } from "lucide-react";
import { useState } from "react";
import { traceReport } from "../traceReport";
import AssertionBuilder from "./AssertionBuilder";
export function TraceID({ id }: { id: string }) {
  const [copied, set] = useState(false);
  return (
    <button
      type="button"
      className="copy-id"
      title={id}
      aria-label={"Copy trace ID " + id}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(id);
          set(true);
          setTimeout(() => set(false), 1800);
        } catch {
          window.prompt("Copy trace ID", id);
        }
      }}
    >
      <code>{id.length > 16 ? id.slice(0, 6) + "…" + id.slice(-5) : id}</code>{" "}
      {copied ? <Check size={14} /> : <Copy size={14} />}
      <span className="sr-only" aria-live="polite">
        {copied ? "Copied" : ""}
      </span>
    </button>
  );
}
type Step = {
  id: string;
  agent_name: string;
  action: unknown;
  observation: unknown;
  error: string | null;
};
type Finding = {
  rule?: { op?: string; operator?: string };
  status: string;
  expected: unknown;
  actual: unknown;
  evidence: {
    path: string;
    present: boolean;
    step_numbers?: number[];
    reason?: string;
    guidance?: string;
  };
};
export type Trace = {
  trace_revision?: string;
  id: string;
  name: string;
  steps: Step[];
  metadata?: Record<string, unknown>;
  final_response: unknown;
  result: null | { verdict: string; results: Finding[]; guidance?: string };
};
const conditionLabels: Record<string, string> = {
  eq: "equal to",
  neq: "different from",
  gt: "greater than",
  lt: "less than",
  contains: "to contain",
  missing: "to be missing",
  regex: "to match",
  forbidden_action: "no recorded call to",
};
function badge(v = "unscored") {
  return <span className={"badge " + v}>{v}</span>;
}
function csv(value: unknown) {
  let s = typeof value === "string" ? value : JSON.stringify(value ?? "");
  if (/^\s*[=+@-]|^[\t\r\n]/.test(s)) s = "'" + s;
  return '"' + s.replaceAll('"', '""') + '"';
}
function download(t: Trace, format: string) {
  const fields = [
    "id",
    "agent_name",
    "action",
    "observation",
    "error",
  ] as const;
  const body =
    format === "html"
      ? traceReport(t)
      : format === "json"
        ? JSON.stringify({ ...t, trace_revision: undefined }, null, 2)
        : [
            fields.join(","),
            ...t.steps.map((s) => fields.map((f) => csv(s[f])).join(",")),
          ].join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([body], {
      type:
        format === "html"
          ? "text/html;charset=utf-8"
          : format === "json"
            ? "application/json"
            : "text/csv",
    }),
  );
  a.download = t.id + "." + format;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export default function TraceViewer({
  rows,
  t,
  open,
  refresh,
  compact = false,
}: {
  refresh: (snapshot: Trace, result: Trace["result"]) => void;
  compact?: boolean;
  rows: Summary[];
  t?: Trace;
  open: (id: string) => void;
}) {
  const [played, replay] = useState<Step[]>();
  return (
    <div
      className={
        compact
          ? ""
          : "grid lg:grid-cols-[310px_minmax(0,1fr)] gap-5 items-start"
      }
    >
      {!compact && (
        <aside className="panel overflow-hidden order-last lg:order-first">
          <h2 className="pad">Trace history</h2>
          {!rows.length && (
            <p className="px-6 pb-6 text-slate-600">
              Run a demo or upload a trace with the SDK.
            </p>
          )}
          <div className="max-h-[55vh] overflow-auto">
            {rows.map((row) => (
              <button
                aria-label={
                  "View " +
                  row.name +
                  " " +
                  row.id +
                  " " +
                  (row.result?.verdict ?? "unscored")
                }
                key={row.id}
                aria-pressed={t?.id === row.id}
                className="w-full cursor-pointer text-left border-t border-slate-100 p-5 hover:bg-slate-50 aria-pressed:bg-indigo-50 flex justify-between gap-2 items-center"
                onClick={() => open(row.id)}
              >
                <span className="min-w-0">
                  <b className="block truncate">{traceTitle(row)}</b>
                  <code className="block truncate text-slate-600">
                    {row.id}
                  </code>
                </span>
                {badge(row.result?.verdict)}
              </button>
            ))}
          </div>
        </aside>
      )}
      <section className="panel pad">
        {!t ? (
          <>
            <h2>Inspect a recording</h2>
            <p className="mt-3 text-slate-600">
              Open a trace to see each step and the rules it passed or failed.
            </p>
          </>
        ) : (
          <>
            <div className="flex flex-wrap gap-2 items-center">
              <h2 className="mr-auto wrap-anywhere">{traceTitle(t)}</h2>
              {badge(t.result?.verdict)}
              {agentVersion(t) && (
                <span className="text-sm wrap-anywhere">
                  Agent version {agentVersion(t)}
                </span>
              )}
              {t.metadata?.source === "otlp" && (
                <span className="text-sm">OpenTelemetry</span>
              )}
              {t.metadata?.source === "openai_agents" && (
                <span className="text-sm">OpenAI Agents SDK</span>
              )}
              {t.metadata?.source === "langchain" && (
                <span className="text-sm">LangChain</span>
              )}
              {t.metadata?.source === "langgraph" && (
                <span className="text-sm">LangGraph</span>
              )}
              <button
                aria-label="Replay"
                className="btn btn-sm"
                onClick={() => replay(t.steps)}
              >
                Replay
              </button>
              {t.trace_revision && (
                <button
                  className="btn btn-sm"
                  onClick={async () => {
                    if (
                      !confirm(
                        "Delete this recording and its checks? Saved scenarios and exports will remain.",
                      )
                    )
                      return;
                    try {
                      await api(
                        "/traces/" +
                          encodeURIComponent(t.id) +
                          "?revision=" +
                          t.trace_revision,
                        "DELETE",
                      );
                      location.replace("/dashboard");
                    } catch (error) {
                      alert(String(error));
                    }
                  }}
                >
                  Delete trace
                </button>
              )}
              {["json", "csv", "html"].map((f) => (
                <button
                  aria-label={"Download " + f}
                  key={f}
                  className="btn btn-sm uppercase"
                  onClick={() => download(t, f)}
                >
                  ↓ {f}
                </button>
              ))}
            </div>
            <TraceID key={"copy-" + t.id} id={t.id} />
            <h3 className="font-bold mt-7 mb-2">Assertions</h3>
            {t.result?.guidance && <p>{t.result.guidance}</p>}
            {!t.result && (
              <p>
                No checks yet. Choose a recorded field and set the value you
                expected.
              </p>
            )}
            <AssertionBuilder
              key={t.id + t.trace_revision}
              trace={t}
              refresh={refresh}
            />
            {t.result?.results.map((r, i) =>
              r.evidence.step_numbers ? (
                <div className="border-t border-slate-200 py-3" key={i}>
                  {badge(r.status)} Forbidden action: {actionLabel(r.expected)}
                  <p>
                    {r.status === "pass"
                      ? "No calls found across " +
                        t.steps.length +
                        (t.steps.length === 1 ? " step." : " steps.")
                      : r.status === "fail"
                        ? "Called at " +
                          (r.evidence.step_numbers.length === 1
                            ? "step "
                            : "steps ") +
                          r.evidence.step_numbers.join(", ") +
                          "."
                        : (r.evidence.guidance ??
                          "Insufficient evidence to rule out this action.")}
                  </p>
                </div>
              ) : (
                <div className="border-t border-slate-200 py-3" key={i}>
                  {badge(r.status)} <code>{r.evidence.path}</code>
                  <pre className="mt-1 text-slate-600">
                    Expected{" "}
                    {conditionLabels[r.rule?.op ?? r.rule?.operator ?? "eq"]}{" "}
                    {ruleLabel(r.evidence.path, r.expected)} · Observed{" "}
                    {r.evidence.present
                      ? ruleLabel(r.evidence.path, r.actual)
                      : "missing"}
                  </pre>
                  {r.status === "unknown" && (
                    <p>
                      {r.evidence.guidance ??
                        (!r.evidence.present
                          ? "The recording lacks this field. Check the step and field name."
                          : "The value may be masked or incompatible with this check. Review the recorded type.")}
                    </p>
                  )}
                  {r.status === "fail" && (
                    <p>
                      {r.evidence.path === "steps.owner.observation.owned" &&
                      r.expected === true &&
                      r.actual === false
                        ? "The order belongs to someone else. Verify ownership before cancelling."
                        : r.evidence.path === "final_response"
                          ? "The final reply didn’t meet the rule. Check the last response against your expected outcome."
                          : "Review " +
                            r.evidence.path
                              .replace(
                                /^steps\.(\d+)\./,
                                (_, n) => "step " + (Number(n) + 1) + " → ",
                              )
                              .replaceAll("_", " ")
                              .replaceAll(".", " → ") +
                            " in the recording before revising your rule."}
                    </p>
                  )}
                </div>
              ),
            )}
            <h3 className="font-bold my-4">
              {played === t.steps
                ? "Recorded replay · no tools executed"
                : "Execution timeline"}
            </h3>
            {t.steps.map((s, i) => (
              <article
                key={s.id}
                className="border-l-2 border-indigo-200 pl-4 pb-5"
              >
                <span className="text-xs text-indigo-700 font-semibold">
                  {i + 1} / {s.agent_name}
                </span>
                <pre className="font-semibold my-1">
                  {actionLabel(s.action)}
                </pre>
                <CaptureSummary observation={s.observation} />
                <pre>{JSON.stringify(s.observation)}</pre>
                {s.error && <pre className="fail">{s.error}</pre>}
              </article>
            ))}
            <div className="bg-slate-50 rounded-lg p-4">
              <b>Final response</b>
              <pre>{JSON.stringify(t.final_response)}</pre>
            </div>
          </>
        )}
      </section>
    </div>
  );
}
