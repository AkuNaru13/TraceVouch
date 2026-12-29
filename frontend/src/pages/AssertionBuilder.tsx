import { useState } from "react";
import type { Trace } from "./TraceViewer";
import { api } from "../session";
import { display } from "../scenarios";

const operators: Record<string, string> = {
  eq: "Equals",
  neq: "Does not equal",
  contains: "Contains",
  gt: "Greater than",
  lt: "Less than",
  regex: "Matches regex",
  missing: "Field is missing",
  forbidden_action: "Action is forbidden",
};
function choices(t: Trace) {
  const fields: { path: string; label: string; value: unknown }[] = [];
  function add(path: string, label: string, value: unknown, depth = 0) {
    fields.push({ path, label, value });
    if (depth < 4 && value && typeof value === "object") {
      for (const [k, v] of Object.entries(value)) {
        if (k && !/[.[\]]/.test(k))
          add(path + "." + k, label + " › " + k, v, depth + 1);
      }
    }
  }
  t.steps.forEach((s, i) => {
    for (const k of ["action", "observation", "agent_name", "error"] as const)
      add(
        "steps." + i + "." + k,
        i + 1 + " · " + s.agent_name + " › " + k.replace("_", " "),
        s[k],
      );
  });
  add("final_response", "Final response", t.final_response);
  return fields;
}
export default function AssertionBuilder({
  trace,
  refresh,
}: {
  trace: Trace;
  refresh: (snapshot: Trace, result: Trace["result"]) => void;
}) {
  const [expanded, expand] = useState(false);
  const fields = expanded ? choices(trace) : [];
  const blank = { index: 0, op: "eq", expected: "", custom: "" };
  const [rows, set] = useState([blank]);
  const [busy, wait] = useState(false);
  const [message, note] = useState("");
  function change(i: number, row: typeof blank) {
    set(rows.map((r, j) => (j === i ? row : r)));
    note("");
  }
  async function run() {
    wait(true);
    try {
      const rules = rows.map(({ index, op, expected, custom }) => {
        if (op === "missing") return { path: custom.trim(), op };
        if (op === "forbidden_action")
          return { path: "steps.*.action", op, value: expected };
        const { path, value } = fields[index];

        const text =
          typeof value === "string" ||
          (op === "contains" && !Array.isArray(value));
        const parsed = text ? expected : JSON.parse(expected);
        if (typeof value === "number" && typeof parsed !== "number")
          throw Error("Enter a number.");
        if (typeof value === "boolean" && typeof parsed !== "boolean")
          throw Error("Enter true or false.");
        return { path, op, value: parsed };
      });
      const result = await api("/traces/" + trace.id + "/assert", "POST", {
        rules,
        trace_revision: trace.trace_revision,
      });
      refresh(trace, result);
      note("Checks complete · " + result.verdict);
    } catch (e) {
      note(
        e instanceof SyntaxError
          ? "Use JSON for non-text values, such as true or 42."
          : String(e),
      );
    } finally {
      wait(false);
    }
  }
  return (
    <details
      className="check-builder"
      onToggle={(e) => expand(e.currentTarget.open)}
    >
      <summary>Create assertion</summary>
      <p>These checks update the trace score. The agent won’t run again.</p>
      {expanded && (
        <fieldset disabled={busy}>
          {rows.map((row, i) => {
            const { value } = fields[row.index];
            return (
              <div key={i} className="check-row">
                {row.op === "missing" ? (
                  <label>
                    Field path
                    <input
                      className="input"
                      value={row.custom}
                      placeholder="steps.0.observation.approved"
                      onChange={(e) =>
                        change(i, { ...row, custom: e.target.value })
                      }
                    />
                  </label>
                ) : row.op === "forbidden_action" ? (
                  <p>All recorded steps</p>
                ) : (
                  <label>
                    Recorded field
                    <select
                      className="select"
                      value={row.index}
                      onChange={(e) =>
                        change(i, { ...blank, index: Number(e.target.value) })
                      }
                    >
                      {fields.map((f, j) => (
                        <option key={f.path} value={j}>
                          {f.label}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <label>
                  Condition
                  <select
                    className="select"
                    aria-label="Condition"
                    value={row.op}
                    onChange={(e) =>
                      change(i, {
                        ...row,
                        op: e.target.value,
                        custom: fields[row.index].path,
                        expected: "",
                      })
                    }
                  >
                    {Object.entries(operators)
                      .filter(([op]) =>
                        op === "regex"
                          ? typeof value === "string"
                          : op === "contains"
                            ? typeof value === "string" || Array.isArray(value)
                            : ["gt", "lt"].includes(op)
                              ? typeof value === "number"
                              : true,
                      )
                      .map(([op, label]) => (
                        <option key={op} value={op}>
                          {label}
                        </option>
                      ))}
                  </select>
                </label>
                {row.op !== "missing" && (
                  <label>
                    {row.op === "forbidden_action"
                      ? "Forbidden action"
                      : "Expected value"}
                    <input
                      className="input"
                      placeholder={
                        typeof value === "string" ||
                        row.op === "forbidden_action"
                          ? "Text"
                          : typeof value === "boolean"
                            ? "true or false"
                            : "JSON value"
                      }
                      value={row.expected}
                      onChange={(e) =>
                        change(i, { ...row, expected: e.target.value })
                      }
                    />
                  </label>
                )}
                <div className="col-span-full">
                  {row.op === "missing" ? (
                    "Use a dotted path with zero-based step indexes."
                  ) : row.op === "forbidden_action" ? (
                    "A pass requires metadata.completed set to true and named actions."
                  ) : (
                    <>
                      Recorded value <code>{display(value)}</code>
                    </>
                  )}{" "}
                  {rows.length > 1 && (
                    <button
                      className="btn btn-sm"
                      onClick={() => set(rows.filter((_, j) => j !== i))}
                    >
                      Remove check {i + 1}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
          <div className="flex flex-wrap gap-2">
            <button
              className="btn btn-primary"
              disabled={rows.some((r) =>
                r.op === "missing" ? !r.custom.trim() : !r.expected,
              )}
              onClick={run}
            >
              Run checks
            </button>
            <button
              className="btn"
              disabled={rows.length >= 32}
              onClick={() => set([...rows, blank])}
            >
              Add check
            </button>
          </div>
        </fieldset>
      )}
      <output>{message}</output>
    </details>
  );
}
