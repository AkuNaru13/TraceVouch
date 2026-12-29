import { useState } from "react";
import {
  agentVersion,
  type Api,
  type Draft,
  type Step,
  type Verdict,
} from "../scenarios";
import type { Trace } from "./TraceViewer";

type Comparison = {
  baseline: Trace;
  candidate: Trace;
  comparison: {
    verdict: Verdict;
    final_response: Verdict;
    reasons: string[];
    steps: {
      id: string;
      baseline_id?: string | null;
      candidate_id?: string | null;
      verdict: Verdict;
      fields: Record<string, Verdict>;
    }[];
  };
};
function index(trace?: Trace) {
  return new Map(trace?.steps.map((s, i) => [s.id, { ...s, position: i + 1 }]));
}
type Summary = import("./Dashboard").Summary;

function related(a: Summary, b: Summary) {
  return a.agent_name && b.agent_name
    ? a.agent_name === b.agent_name
    : a.name === b.name;
}

function defaults(rows: Summary[]) {
  const newest = new Map<string, string>();
  for (const row of rows) {
    const key = row.agent_name ? "agent:" + row.agent_name : "name:" + row.name;
    const candidate = newest.get(key);
    if (candidate) return [row.id, candidate];
    newest.set(key, row.id);
  }
  return [rows[1]?.id ?? "", rows[0]?.id ?? ""];
}

export default function VisualDiff({
  api,
  create,
  rows,
}: {
  api: Api;
  create: Draft;
  rows: Summary[];
}) {
  const [selection, select] = useState<string[]>();
  const ids = selection ?? defaults(rows);
  const [leftTrace, rightTrace] = ids.map((id) =>
    rows.find((row) => row.id === id),
  );
  const same = !!ids[0] && ids[0] === ids[1];
  const [report, set] = useState<Comparison>();
  const pair = report ? [report.baseline, report.candidate] : [];
  const [error, fail] = useState("");
  const [busy, wait] = useState(false);
  const a = index(pair[0]),
    b = index(pair[1]);
  const lines = (report?.comparison.steps ?? []).map(
    ({ id, baseline_id = id, candidate_id = id, verdict, fields }) => {
      const left = baseline_id ? a.get(baseline_id) : undefined,
        right = candidate_id ? b.get(candidate_id) : undefined;
      const step: Step = (right ?? left)!;
      return { id, left, right, fields, expected_verdict: verdict, step };
    },
  );
  const bySpan = report?.comparison.steps.some((row) => "baseline_id" in row);
  const ambiguous = report?.comparison.reasons.includes("ambiguous_alignment");
  const changes = lines.filter(
    (x) =>
      x.expected_verdict === "fail" || Object.values(x.fields).includes("fail"),
  );
  const verdict = report?.comparison.verdict;
  const duplicateIds =
    new Set(changes.map((row) => row.step.id)).size !== changes.length;
  function draft() {
    create({
      name: pair[1].name + " changes",
      description: pair[0].id + " → " + pair[1].id,
      steps: changes.map(({ step, expected_verdict }, i) => ({
        id: duplicateIds ? "change-" + (i + 1) : step.id,
        agent_name: step.agent_name,
        action: step.action,
        observation: step.observation,
        error: step.error,
        expected_verdict,
      })),
    });
  }
  return (
    <>
      <h1>Compare traces</h1>
      <form
        className="panel pad grid gap-4 sm:grid-cols-[1fr_1fr_auto] items-end"
        onChange={() => set(undefined)}
        onSubmit={async (e) => {
          e.preventDefault();
          if (same) return;
          select(ids);
          fail("");
          wait(true);
          try {
            set(undefined);
            const [baseline, candidate] = ids.map(encodeURIComponent);
            set(await api("/traces/" + baseline + "/compare/" + candidate));
          } catch (err) {
            fail(String(err));
          } finally {
            wait(false);
          }
        }}
      >
        {["Baseline", "Candidate"].map((k, i) => (
          <label key={k}>
            {k}
            <select
              className="select"
              name={k}
              required
              disabled={busy}
              value={ids[i]}
              onChange={(event) => {
                const next = [...ids];
                next[i] = event.target.value;
                select(next);
                fail("");
              }}
            >
              <option value="">Select trace</option>
              {rows.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.id} · {t.name}
                  {agentVersion(t) && " · Version " + agentVersion(t)}
                </option>
              ))}
            </select>
          </label>
        ))}
        <button
          aria-label="Compare"
          className="btn btn-primary"
          disabled={busy || same}
        >
          Compare
        </button>
      </form>
      {same && <output>Choose two different recordings.</output>}
      {leftTrace && rightTrace && !related(leftTrace, rightTrace) && (
        <output>
          These traces start with different agents. Check that they cover the
          same task before comparing.
        </output>
      )}
      {error && <p role="alert">{error}</p>}
      {!rows.length && (
        <p>Import recordings or run demos on the dashboard first.</p>
      )}
      {report && (
        <section className="panel pad space-y-5">
          {pair.some(agentVersion) && (
            <p className="wrap-anywhere">
              Baseline version {agentVersion(pair[0]) || "unversioned"} →
              Candidate version {agentVersion(pair[1]) || "unversioned"}
            </p>
          )}
          <div className="flex gap-3 items-center flex-wrap">
            <output className={"badge " + verdict}>{verdict}</output>
            <b>
              {ambiguous
                ? "Step order uncertain"
                : changes.length + " of " + lines.length + " steps differ"}
            </b>
            <button
              aria-label="Create scenario from diff"
              className="btn ml-auto"
              disabled={!changes.length}
              onClick={draft}
            >
              Create scenario from diff
            </button>
          </div>
          {report.comparison.reasons.includes("redacted") && (
            <p>
              Masked values cannot be compared. Visible changes are still shown.
            </p>
          )}
          {report.comparison.reasons.includes("incomplete_execution") && (
            <p>
              One or both recordings are incomplete. Compare again after all
              calls finish.
            </p>
          )}
          <div className="space-y-2">
            <h2>
              Final response{" "}
              <span className={"badge " + report.comparison.final_response}>
                {report.comparison.final_response}
              </span>
            </h2>
            {report.comparison.final_response !== "pass" && (
              <div className="grid gap-4 sm:grid-cols-2">
                {pair.map((t, i) => (
                  <div key={i} className="min-w-0">
                    <b>{i ? "Candidate" : "Baseline"}</b>
                    <pre className="whitespace-pre-wrap wrap-anywhere">
                      {JSON.stringify(t.final_response, null, 2)}
                    </pre>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="table table-fixed min-w-[520px]">
              <caption className="text-left pb-4">
                {ambiguous
                  ? "These spans could not be paired reliably. Review the original recordings."
                  : bySpan
                    ? "Spans matched by parent, agent, operation and occurrence."
                    : "Steps aligned by ID. Added and removed steps count as changes on complete recordings."}{" "}
                Recorded execution times are shown for reference.
              </caption>
              <thead>
                <tr>
                  <th className="w-32">Step</th>
                  <th>Baseline</th>
                  <th>Candidate</th>
                </tr>
              </thead>
              <tbody>
                {lines.map(({ left, right, id, expected_verdict, fields }) => (
                  <tr
                    key={JSON.stringify([left?.id, right?.id])}
                    className="align-top"
                  >
                    <th className="break-all">
                      {left && right && left.id !== right.id
                        ? left.id + " → " + right.id
                        : id}
                      <br />
                      <span className={"badge " + expected_verdict}>
                        {expected_verdict}
                      </span>
                    </th>
                    {[left, right].map((s, i) => (
                      <td key={i}>
                        {s ? (
                          (
                            [
                              "position",
                              "agent_name",
                              "action",
                              "observation",
                              "error",
                            ] as const
                          ).map((k) => (
                            <div
                              className={
                                "p-2 rounded " +
                                (ambiguous || fields[k] === "pass"
                                  ? ""
                                  : fields[k] === "unknown"
                                    ? "unknown"
                                    : i
                                      ? "fail"
                                      : "pass")
                              }
                              key={k}
                            >
                              <b>{k}</b>
                              <pre>{JSON.stringify(s[k], null, 2)}</pre>
                            </div>
                          ))
                        ) : (
                          <span className={expected_verdict}>
                            {ambiguous ? "Unpaired" : "Missing step"}
                          </span>
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}
