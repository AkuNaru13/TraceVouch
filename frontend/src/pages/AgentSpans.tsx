import { useMemo } from "react";
import type { Trace } from "./TraceViewer";
import { actionLabel } from "../scenarios";

type Span = {
  span_id: string;
  parent_span_id: string | null;
  name: string;
  kind: "agent" | "tool" | "model" | "span";
  missing_parent_id?: string;
  partial_usage?: boolean;
  status: "completed" | "error" | "unfinished";
  start_ms: number;
  duration_ms?: number;
  step_id?: string;
  error_type?: string;
};

// Metadata is user-importable. Only display a rooted, parent-first recording.
function group(trace: Trace) {
  const spans = trace.metadata?.spans;
  if (!Array.isArray(spans) || !spans.length) return null;
  const steps = new Map(trace.steps.map((s, i) => [s.id, i]));
  const children = new Map<string | null, Span[]>();
  for (const s of spans) {
    if (
      !s ||
      typeof s.span_id !== "string" ||
      !s.span_id ||
      children.has(s.span_id) ||
      typeof s.name !== "string" ||
      !["agent", "tool", "model", "span"].includes(s.kind) ||
      !["completed", "error", "unfinished"].includes(s.status) ||
      !Number.isFinite(s.start_ms) ||
      s.start_ms < 0 ||
      (s.duration_ms !== undefined &&
        (!Number.isFinite(s.duration_ms) || s.duration_ms < 0)) ||
      (s.error_type !== undefined && typeof s.error_type !== "string") ||
      (s.step_id !== undefined && !steps.has(s.step_id))
    )
      return null;
    if (s.parent_span_id === null && !children.has(null))
      children.set(null, []);
    const siblings = children.get(s.parent_span_id);
    if (!siblings) return null;
    siblings.push(s);
    children.set(s.span_id, []);
  }
  const stack = (children.get(null) ?? [])
    .reverse()
    .map((span) => ({ span, depth: 0 }));
  const rows = [];
  while (stack.length) {
    const { span, depth } = stack.pop()!;
    rows.push({
      span,
      depth,
      index: span.step_id ? steps.get(span.step_id) : undefined,
    });
    for (const child of children.get(span.span_id)!.reverse())
      stack.push({ span: child, depth: depth + 1 });
  }
  return rows;
}

export default function AgentSpans({
  trace,
  active,
  seek,
}: {
  trace: Trace;
  active: number;
  seek: (i: number) => void;
}) {
  const rows = useMemo(() => group(trace), [trace]);
  if (!rows) return null;
  const agents = rows.filter(({ span }) => span.kind === "agent").length;
  return (
    <section className="panel pad" aria-label="Agent calls">
      <div className="flex items-baseline justify-between gap-2 flex-wrap">
        <h2>Agent calls</h2>
        <span className="text-sm">
          {agents} agent {agents === 1 ? "run" : "runs"} ·{" "}
          {rows.filter(({ span }) => span.kind === "tool").length} tool calls ·{" "}
          {rows.length} spans
        </span>
      </div>
      <p className="text-sm my-2">
        Nested calls appear below their caller. Select a step to inspect it.
        Times start at the beginning of the run.
      </p>
      <ol className="call-tree">
        {rows.map(({ span, depth, index }) => (
          <li
            key={span.span_id}
            style={{ marginInlineStart: Math.min(depth, 5) * 14 }}
            data-active={index === active}
          >
            <div>
              <span className="text-xs">
                {
                  {
                    agent: "Agent",
                    tool: "Tool",
                    model: "Model",
                    span: "Span",
                  }[span.kind]
                }{" "}
                · +{span.start_ms} ms
              </span>
              <strong className="block wrap-anywhere">
                {span.kind === "agent" ? span.name : actionLabel(span.name)}
              </strong>
              {span.missing_parent_id && (
                <small>Parent span not received</small>
              )}
              {span.partial_usage && (
                <small>
                  Partial usage · Only reported tokens with rates contribute to
                  cost
                </small>
              )}
            </div>
            <div className="text-sm wrap-anywhere">
              <span className={span.status === "error" ? "fail" : ""}>
                {span.error_type || span.status}
              </span>
              {span.duration_ms !== undefined && <> · {span.duration_ms} ms</>}
            </div>
            {index !== undefined && (
              <button
                className="btn btn-sm"
                aria-pressed={index === active}
                onClick={() => seek(index)}
              >
                Step {index + 1}
              </button>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
