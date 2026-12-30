import { ChartNoAxesColumn, ChevronDown } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../session";

type Totals = {
  input_tokens: number;
  output_tokens: number;
  calls: number;
  unpriced: number;
  partial: number;
  missing_input?: number;
  missing_output?: number;
  estimated_usd: number;
  budget?: { monthly_usd: number; warning_percent: number };
  status?: "warning" | "reached" | "incomplete" | "below";
};
type Entry = Totals & { name: string };
type Report = {
  month: string;
  total: Totals;
  demo?: { total: Totals; agents: Entry[] };
  agents: Entry[];
  models: Entry[];
  skipped: number;
};
function usd(value: number) {
  return value > 0 && value < 0.000001
    ? "< $0.000001"
    : value.toLocaleString("en-US", {
        style: "currency",
        currency: "USD",
        maximumFractionDigits: 6,
      });
}
function price(row: Totals) {
  if (row.partial)
    return row.estimated_usd
      ? usd(row.estimated_usd) + " · Partial data"
      : "Partial data";
  if (!row.calls) return "No usage";
  if (row.calls === row.unpriced) return "Unpriced";
  return usd(row.estimated_usd) + (row.unpriced ? " + unpriced" : "");
}
function tokens(value: number, missing?: number) {
  if (!missing) return value.toLocaleString();
  return value ? value.toLocaleString() + " + unknown" : "Unknown";
}
function status(row: Totals) {
  if (!row.budget) return "No budget";
  const label =
    row.status === "reached"
      ? "Budget reached"
      : row.status === "warning"
        ? "Warning"
        : row.status === "incomplete"
          ? "Partial data"
          : "Below threshold";
  return usd(row.budget.monthly_usd) + " · " + label;
}

export default function UsagePanel({ refresh }: { refresh: object }) {
  const [data, set] = useState<Report>();
  const [message, note] = useState("");
  const [scope, select] = useState("");
  const [busy, wait] = useState(false);
  const [models, showModels] = useState(false);
  useEffect(() => {
    let active = true;
    api("/usage")
      .then((d) => {
        if (active) {
          set(d);
          note("");
        }
      })
      .catch(() => {
        if (active) {
          set(undefined);
          note("Usage unavailable. Refresh the dashboard to retry.");
        }
      });
    return () => {
      active = false;
    };
  }, [refresh]);
  if (!data) return message ? <p role="alert">{message}</p> : null;
  const { total, agents, demo } = data;
  const demoOnly =
    demo && demo.total.calls > 0 && !total.calls && !data.skipped;
  const summary = demoOnly ? demo.total : total;
  const month = new Date(data.month + "-01T00:00:00Z").toLocaleDateString(
    "en-US",
    {
      month: "short",
      year: "numeric",
      timeZone: "UTC",
    },
  );
  const selected = agents.find((a) => a.name === scope) ?? total;
  const warnings = [{ ...total, name: "Workspace" }, ...agents].filter(
    (r) => r.status === "warning" || r.status === "reached",
  );
  async function save(form: FormData | null) {
    wait(true);
    note("");
    try {
      const report = await api("/usage/budget", "PUT", {
        agent: scope || null,
        monthly_usd: form ? Number(form.get("amount")) : null,
        warning_percent: form ? Number(form.get("warning")) : 80,
      });
      set(report);
      note(form ? "Budget saved" : "Budget removed");
    } catch {
      note(
        "Couldn’t update the budget. Use a positive USD amount in whole cents and a warning from 1 to 100%.",
      );
    } finally {
      wait(false);
    }
  }
  return (
    <section className="panel usage-panel" aria-label="Usage and budgets">
      <details>
        <summary>
          <ChartNoAxesColumn size={18} />
          Usage and budgets
          <span>
            {month} UTC · {demoOnly && "Demo · "}
            {summary.calls > 0 && (
              <>
                {(
                  summary.input_tokens + summary.output_tokens
                ).toLocaleString()}{" "}
                {summary.partial || data.skipped ? "known tokens" : "tokens"}{" "}
                ·{" "}
              </>
            )}
            {data.skipped ? "Partial data" : price(summary)}
            {demoOnly && " simulated"}
          </span>
          <ChevronDown size={16} />
        </summary>
        <div className="space-y-4 mt-4">
          <p className="text-sm">
            Monthly estimates use the rates recorded with each call. Dashboard
            filters don’t affect totals.
          </p>
          {demo && demo.total.calls > 0 && (
            <details className="demo-usage">
              <summary>
                <ChartNoAxesColumn size={16} aria-hidden="true" />
                Demo usage
                <span>
                  {demo.total.calls} calls · {price(demo.total)} simulated
                </span>
                <ChevronDown size={16} aria-hidden="true" />
              </summary>
              <ul>
                {demo.agents.map((row) => (
                  <li key={row.name}>
                    <strong>{row.name.replace(/ \(demo\)$/, "")}</strong>
                    <span>
                      {(row.input_tokens + row.output_tokens).toLocaleString()}{" "}
                      tokens
                    </span>
                    <span>{price(row)}</span>
                  </li>
                ))}
              </ul>
              <p>
                Excluded from spending totals and budget alerts. No charges.
              </p>
            </details>
          )}
          {total.partial > 0 && (
            <p className="unknown">
              Missing token counts for {total.partial}{" "}
              {total.partial === 1 ? "call" : "calls"}. Totals include only
              reported tokens and known costs. Actual spending may be higher.
            </p>
          )}
          {total.unpriced > 0 && (
            <p className="unknown">
              {total.unpriced} unpriced calls. Their tokens count toward usage,
              but their cost is unknown.
            </p>
          )}
          {data.skipped > 0 && (
            <p>Skipped {data.skipped} recordings with invalid usage.</p>
          )}
          {!demoOnly && (
            <div className="flex gap-2">
              {["Agents", "Models"].map((label, i) => (
                <button
                  key={label}
                  className="btn btn-sm"
                  aria-pressed={models === Boolean(i)}
                  onClick={() => showModels(Boolean(i))}
                >
                  {label}
                </button>
              ))}
            </div>
          )}
          {demoOnly && !agents.length && !total.budget ? (
            <p className="text-sm">
              No recorded spending yet. Set a monthly alert below.
            </p>
          ) : (
            <div className="usage-table">
              <table aria-label="Monthly spending">
                <thead>
                  <tr>
                    <th>{models ? "Model" : "Agent"}</th>
                    <th>Calls</th>
                    <th>Input tokens</th>
                    <th>Output tokens</th>
                    <th>Estimated USD</th>
                    <th>Budget</th>
                  </tr>
                </thead>
                <tbody>
                  {[
                    ...(models ? data.models : agents),
                    { ...total, name: "Workspace total" },
                  ].map((row, i) => (
                    <tr key={i}>
                      <th scope="row">{row.name}</th>
                      <td>{row.calls}</td>
                      <td>{tokens(row.input_tokens, row.missing_input)}</td>
                      <td>{tokens(row.output_tokens, row.missing_output)}</td>
                      <td>
                        {data.skipped && !row.calls
                          ? "Partial data"
                          : price(row)}
                      </td>
                      <td>
                        {models && i < data.models.length ? "—" : status(row)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {!total.calls && !demo?.total.calls && !data.skipped && (
            <p>
              No model usage recorded. Call <code>client.record_usage()</code>{" "}
              inside a recorded agent or tool to track tokens.
            </p>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void save(new FormData(e.currentTarget));
            }}
          >
            <fieldset
              disabled={busy}
              className="flex items-end flex-wrap gap-3"
            >
              <label>
                Budget for
                <select
                  className="select"
                  value={scope}
                  onChange={(e) => {
                    select(e.target.value);
                    note("");
                  }}
                >
                  <option value="">Entire workspace</option>
                  {agents.map((a) => (
                    <option key={a.name} value={a.name}>
                      {a.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Monthly USD
                <input
                  key={"amount" + scope + selected.budget?.monthly_usd}
                  name="amount"
                  type="number"
                  className="input"
                  min="0.01"
                  max="1000000000"
                  step="0.01"
                  required
                  defaultValue={selected.budget?.monthly_usd}
                  placeholder="25.00"
                />
              </label>
              <label>
                Warn at (%)
                <input
                  key={"warning" + scope + selected.budget?.warning_percent}
                  name="warning"
                  type="number"
                  className="input"
                  min="1"
                  max="100"
                  required
                  defaultValue={selected.budget?.warning_percent ?? 80}
                />
              </label>
              <button className="btn btn-primary">Save budget</button>
              {selected.budget && (
                <button
                  type="button"
                  className="btn"
                  onClick={() => void save(null)}
                >
                  Remove budget
                </button>
              )}
            </fieldset>
            <p className="text-sm mt-2">
              Alerts appear here after refresh. They don’t stop agents or limit
              provider charges.
            </p>
            {message && <p aria-live="polite">{message}</p>}
          </form>
        </div>
      </details>
      {warnings.map((r, i) => (
        <output key={i} className={r.status === "reached" ? "fail" : "unknown"}>
          {r.name} · {price(r)} of {status(r)}
        </output>
      ))}
    </section>
  );
}
