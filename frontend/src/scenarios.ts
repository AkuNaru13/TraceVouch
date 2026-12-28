import type { Trace } from "./pages/TraceViewer";
export type Step = Trace["steps"][number];
export type Verdict = "pass" | "fail" | "unknown";
export type Scenario = {
  id?: string;
  name: string;
  description: string;
  steps: (Step & { expected_verdict: Verdict })[];
};
export type Draft = (s: Scenario) => void;
export type Api = (
  path: string,
  method?: string,
  body?: unknown,
) => Promise<any>;
export function agentVersion(trace: Pick<Trace, "metadata">): string {
  const version = trace.metadata?.agent_version;
  return typeof version === "string" &&
    /^[a-zA-Z0-9][a-zA-Z0-9._+-]{0,63}$/.test(version)
    ? version
    : "";
}

export function display(x: unknown): string {
  return typeof x === "string" ? x : JSON.stringify(x, null, 2);
}
// Keep recorded identifiers intact for assertions, editing and data exports.
export function actionLabel(value: unknown): string {
  if (
    typeof value !== "string" ||
    !/^[a-zA-Z][a-zA-Z0-9]*(?:_[a-zA-Z0-9]+)+$/.test(value)
  )
    return display(value);
  return value[0].toUpperCase() + value.slice(1).replaceAll("_", " ");
}
export function ruleLabel(path: string, value: unknown) {
  return String(path).endsWith(".action")
    ? actionLabel(value)
    : JSON.stringify(value);
}
export function imported(trace: Trace): Scenario {
  const value = display(trace.final_response).trim().toLowerCase();
  const verdict: Verdict =
    value === "pass" || value === "fail" ? value : "unknown";
  return {
    name: trace.name,
    description: "Final response: " + display(trace.final_response),
    steps: trace.steps.map((s) => ({ ...s, expected_verdict: verdict })),
  };
}

export function traceTitle(t: Pick<Trace, "id" | "name">) {
  const demo = /^(order-cancel|wrong-owner|missing-owner)-[a-f0-9]{8}$/.exec(
    t.id,
  )?.[1];
  const label =
    demo === "order-cancel"
      ? "Order cancellation"
      : demo === "wrong-owner"
        ? "Wrong owner"
        : demo
          ? "Missing evidence"
          : "";
  return label ? label + " · " + t.name : t.name || t.id;
}
