import type { Trace } from "./pages/TraceViewer";
import { actionLabel, agentVersion } from "./scenarios";

const styles = `
*{box-sizing:border-box}
body{margin:0;background:#f5f7fb;color:#182437;font:16px/1.55 system-ui,sans-serif;overflow-wrap:anywhere}
main{max-width:900px;margin:auto;padding:clamp(16px,5vw,48px)}
header,footer{color:#485a71;font-size:.875rem}
header{display:flex;flex-wrap:wrap;justify-content:space-between;gap:8px;border-bottom:2px solid #334ec3;padding-bottom:16px}
h1{line-height:1.15;margin:28px 0 8px}
h2{font-size:1.2rem;margin:32px 0 12px}
ol{list-style:none;padding:0;border:1px solid #d5deea;border-radius:12px;background:white}
li{display:grid;grid-template-columns:3ch minmax(0,1fr) auto;gap:12px;padding:16px;align-items:start;break-inside:avoid}
li+li{border-top:1px solid #d5deea}
small,code{display:block;color:#485a71}
strong{text-transform:uppercase;font-size:.8rem;letter-spacing:.04em;border-radius:6px;padding:4px 8px;background:#edf0f7}
.pass{background:#dcf7ec;color:#086950}
.fail{background:#ffe6ec;color:#a32140}
.unknown{background:#fff0d7;color:#854509}
footer{margin-top:32px}
@media(max-width:480px){li{grid-template-columns:3ch 1fr}li strong{grid-column:2;justify-self:start}}
@media print{body{background:white}main{padding:0}h2{break-after:avoid}}
`;

// Imported values enter the document as text nodes.
export function traceReport(trace: Trace) {
  const doc = document.implementation.createHTMLDocument(
    "TraceVouch trace report",
  );
  doc.documentElement.lang = "en";
  const charset = doc.createElement("meta");
  charset.setAttribute("charset", "utf-8");
  const policy = doc.createElement("meta");
  policy.httpEquiv = "Content-Security-Policy";
  policy.content =
    "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'";
  const viewport = doc.createElement("meta");
  viewport.name = "viewport";
  viewport.content = "width=device-width, initial-scale=1";
  doc.head.prepend(charset, policy, viewport);
  function add(parent: HTMLElement, tag: string, text = "") {
    const node = doc.createElement(tag);
    node.textContent = text;
    parent.append(node);
    return node;
  }
  function status(parent: HTMLElement, value: string) {
    const badge = add(parent, "strong", value);
    if (["pass", "fail", "unknown"].includes(value)) badge.className = value;
  }
  add(doc.head, "style", styles);
  const main = add(doc.body, "main");
  const header = add(main, "header");
  add(header, "b", "TraceVouch / Trace report");
  add(header, "span", "Exported " + new Date().toISOString());
  add(main, "h1", trace.name);
  add(main, "code", trace.id);
  if (agentVersion(trace))
    add(main, "p", "Agent version " + agentVersion(trace));
  status(add(main, "p"), trace.result?.verdict ?? "Unscored");

  if (trace.result?.guidance) add(main, "p", trace.result.guidance);
  const checks = trace.result?.results ?? [];
  add(main, "h2", "Assertions · " + checks.length);
  if (!checks.length) add(main, "p", "No assertions recorded.");
  else {
    const list = add(main, "ol");
    checks.forEach((check, i) => {
      const row = add(list, "li");
      add(row, "small", String(i + 1));
      const info = add(row, "div");
      add(info, "code", check.evidence.path);
      add(
        info,
        "small",
        (check.rule?.op ?? check.rule?.operator ?? "Check") +
          (check.evidence.present ? " · Field present" : " · Field missing"),
      );
      if (check.evidence.guidance) add(info, "p", check.evidence.guidance);
      status(row, check.status);
    });
  }

  add(main, "h2", "Execution steps · " + trace.steps.length);
  const steps = add(main, "ol");
  trace.steps.forEach((step, i) => {
    const row = add(steps, "li");
    add(row, "small", String(i + 1));
    const info = add(row, "div");
    add(
      info,
      "b",
      typeof step.action === "string"
        ? actionLabel(step.action)
        : "Structured action",
    );
    add(info, "small", step.agent_name);
    if (step.error) status(row, "Error");
  });
  add(
    main,
    "footer",
    "This snapshot omits assertion values, structured actions, observations, error details and final responses. Review names, action labels and field paths before sharing.",
  );
  return "<!doctype html>" + doc.documentElement.outerHTML;
}
