# TraceVouch Python SDK

Requires Python 3.10+ and a running TraceVouch API. From the repository root, install with `pip install ./src/sdk`. Use `pip install tracevouch-sdk` only after an official index release.

## Record a Python agent

Start the local API, create a local account, then set `TRACEVOUCH_EMAIL` and
`TRACEVOUCH_PASSWORD` for this example. Install from this checkout. The
published 0.2.1 artifacts predate these decorators.

```python
import os
from tracevouch_sdk import TraceVouchClient

client = TraceVouchClient(api_key=os.environ["API_TOKEN"])
client.login(os.environ["TRACEVOUCH_EMAIL"], os.environ["TRACEVOUCH_PASSWORD"])

@client.tool()
def send_email():
    return "Simulated only"

@client.record("Email assistant")
def agent():
    send_email()
    return "Done"

print(agent())
```

Refresh the dashboard and open **Email assistant**. Under **Create assertion**,
choose the first action, select **Equals**, enter `save_draft` and run the check.
The recorded call is `send_email`, so the check fails. This example sends no email.

## Agent versions

Set a public release label for the workflow recorded by one client.

```python
from tracevouch_sdk import TraceVouchClient

client = TraceVouchClient(agent_version="review-2.1.0")
# Log in before recording to view runs in a personal workspace.
```

The Python decorators, LangChain and LangGraph callbacks and OpenAI Agents
processor write the label to `metadata.agent_version`. It describes the whole
run, including nested calls. Use a separate client for a different version.
Use 1–64 ASCII letters, digits, dots, underscores, plus signs or hyphens.
Start with a letter or digit. Do not include credentials or personal data.

Manual uploads keep their original metadata. Set `metadata.agent_version`
explicitly in imported JSON. This setting does not change OTLP ingestion or
the SDK package version. The label is supplied by the producer and does
not verify the deployed code.

## Capture profiles

Decorated tools omit return values by default. To record selected decisions,
create a reusable profile and use it inside a recorded agent.

```python
from tracevouch_sdk import CaptureProfile

review = CaptureProfile("review", ("approved", "signed"))

@client.tool(capture=review)
def check_review():
    return {"approved": False, "signed": True, "document": "omitted"}

@client.record("Reviewer")
def review_change():
    return check_review()

review_change()
```

Check `steps.0.observation.signals.approved` with `eq` and a Boolean value.
A recorded false is distinct from an absent flag. The latter yields
`unknown` with reason `not_captured`, even for a `missing` rule on that flag.
Inspect `observation.unavailable` for selected fields that were not captured.

Use 1–12 unique names in a tuple. Profile and field names start with an
ASCII letter and contain up to 40 letters, digits or underscores. Common
credential names are rejected. Use public labels and non-sensitive flags.
Only top-level Boolean values from plain dictionaries qualify. Strings,
numbers, nested values and custom mappings are omitted. No arguments are
captured. Profiles apply to Python tool decorators, not manual uploads,
framework callbacks or OTLP. The tool’s return value is unchanged.

## Track delegated work

Use the same authenticated client for a coordinator, its agents and their tools.

```python
@client.tool()
def find_sources():
    return ["synthetic reference"]

@client.record("Researcher")
def research():
    return find_sources()

@client.tool()
def save_draft():
    return "draft"

@client.record("Coordinator")
def coordinate():
    research()
    return save_draft()

coordinate()
```

Open **Timeline → Agent calls**. The coordinator owns the researcher and
the draft tool. The researcher owns the source lookup. Select a numbered
step to inspect its observation and assertion verdict.

The outer call uploads one trace. Nested calls share that trace within
the same client. Independent clients and concurrent top-level calls start
separate traces. Both synchronous and asyncio functions work, including
awaited parallel tasks. Context does not propagate across processes or
arbitrary thread pools. Streaming generators and automatic discovery of
third-party tools are unsupported.

Each entry in `metadata.spans` describes one call. Its `span_id` identifies
the call, and `parent_span_id` identifies its direct caller (null at the root).
The span includes `kind`, `name`, `agent_name`, `start_ms` relative to the
run, `duration_ms` for finished calls and a status of `completed`, `error`
or `unfinished`. Parent durations include children and can overlap. Await
all tools before returning. Work still running when the root returns is
marked unfinished and later updates are ignored. The recorder also sets
`metadata.completed` to false and marks a successfully returned root as
unfinished. An errored root keeps its error. Await background work and
record again to obtain a complete trace.

Tool spans link to ordinary trace steps by `step_id`. Steps remain in call
start order for existing assertions. A run without tools or a root exception
also records the agent as a step. Existing recordings without spans retain
their original step view. The API’s 100 KiB trace limit includes span metadata.

The SDK sends names, timings, completion flags and exception class names to
the configured API. Use non-sensitive names. By default, arguments, outputs and exception
messages are omitted. Completion means the call returned, not that it was correct.
Upload runs before returning to the caller and can add network latency. Async
agents offload the upload to a worker thread. A failed upload logs a warning
without retrying or changing the agent’s result. Use one client per workspace.

For existing JSON recordings use `client.upload_trace(trace)`. To verify the
first tool in a recorded run with the SDK:

```python
def check_draft(trace_id):
    return client.run_assertion(trace_id, [
        {"path": "steps.0.action", "op": "eq", "value": "save_draft"}
    ])
```

## Measure usage and spending

Sign in first. Inside a recorded agent or tool, report the input and output
counts returned by the model provider **once per request**. For example, the
following synthetic recording uses illustrative USD rates and makes no model
request.

```python
@client.record("Research assistant")
def research():
    client.record_usage(
        model="example-model",
        input_tokens=2000,
        output_tokens=1000,
        input_per_million=2.00,
        output_per_million=6.00,
    )

research()
print(client.usage()["agents"])
client.set_budget(25.00, warning_percent=80)
client.set_budget(5.00, warning_percent=90, agent="Research assistant")
```

The example adds 3,000 tokens and an estimated $0.01. Replace the numbers
with actual counts and the applicable rates. Omit both rates for unpriced
calls or use two zeroes for a known free model. Rates are stored with the
call, so new prices do not change old estimates. Use non-sensitive labels.
Separate cached or discounted usage into non-overlapping calls at the
appropriate rates. Requests without reported counts are outside these totals.

The SDK attributes tool usage to the nearest recorded agent. Parent agents do
not inherit their children's charges. Identical agent names share a budget.
The API aggregates retained traces by the UTC month they were saved, not
the provider billing period. Re-imported traces with new IDs count again.
An estimate is only as complete as the reported usage and is not a bill.

Workspace, agent and model rows include partial measurements in `calls`.
The `partial` counter tracks calls missing one or both counts. Optional
`missing_input` and `missing_output` count gaps for each direction.
`unpriced` counts complete calls without rates. `estimated_usd` includes
only the known, priced portion. A legacy `partial_usage` marker without
details counts as one partial record. The original counts cannot be recovered.
Budget status stays `incomplete` for gaps unless known costs have already
reached the warning or limit. Skipped invalid recordings conservatively
affect all budgets. The manual `record_usage` method still requires both counts.

Open **Dashboard → Usage and budgets** or call `client.usage()` to see agent,
model and workspace totals. `GET /usage` and `PUT /usage/budget` require a
signed-in workspace. Monthly limits are positive USD amounts in whole cents.
Warning percentages are integers from 1 through 100. Use
`client.set_budget(None, agent="Research assistant")` to remove an agent
budget or `client.set_budget(None)` to clear the workspace limit. Alerts are
advisory and appear when you refresh. They do not stop calls or send messages.

## Sensitive fields

Trace upload, validation, scenario writes and assertion requests mask
sensitive keys before transport without modifying the caller's data.
Capture profiles reject those same names. For example, `apiKey`,
`X-API-Key` and `session_id` are protected. Keep credentials out of
free text and operation names. Authentication headers and login fields
are sent as supplied to the configured server.

## Check a reviewed trace

Use the revision returned by the server to check the exact steps you reviewed.

```python
trace = client.get_trace(trace_id, with_revision=True)
print(trace["steps"])
result = client.run_assertion(
    trace_id, rules, trace_revision=trace["trace_revision"]
)
```

HTTP 409 means the trace changed. Fetch it again and review the steps before
resubmitting rules, especially those targeting a step by position. Without a
revision the server checks the current trace and still rejects changes during
evaluation. Revisions cover trace content, excluding assertion results.

## Export OpenTelemetry traces

The development API accepts trace exports over HTTP. Install the development
SDK from source. The project environment already includes `opentelemetry-sdk`
and `opentelemetry-exporter-otlp-proto-http`. In another environment, install
those two packages alongside the SDK. Start the local server and use a local
account. This example uses only synthetic labels and does not call an AI model.

```python
import os
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from tracevouch_sdk import TraceVouchClient

client = TraceVouchClient(api_key=os.environ["API_TOKEN"])
client.login(os.environ["TRACEVOUCH_EMAIL"], os.environ["TRACEVOUCH_PASSWORD"])
provider = TracerProvider()
exporter = OTLPSpanExporter(**client.otlp_http_options())
provider.add_span_processor(BatchSpanProcessor(exporter))
tracer = provider.get_tracer("local-example")
try:
    with tracer.start_as_current_span("Email assistant", attributes={
        "gen_ai.operation.name": "invoke_agent",
        "gen_ai.agent.name": "Email assistant",
    }) as run:
        trace_id = format(run.get_span_context().trace_id, "032x")
        with tracer.start_as_current_span("chat", attributes={
            "gen_ai.operation.name": "chat",
            "gen_ai.request.model": "example-model",
            "gen_ai.usage.input_tokens": 2000,
            "gen_ai.usage.output_tokens": 1000,
            "tracevouch.input_per_million": 2.0,
            "tracevouch.output_per_million": 6.0,
        }):
            pass
        with tracer.start_as_current_span("execute_tool", attributes={
            "gen_ai.operation.name": "execute_tool",
            "gen_ai.tool.name": "save_draft",
        }):
            pass
finally:
    provider.shutdown()

print(client.get_trace(trace_id)["name"])
print(client.run_assertion(trace_id, [
    {"path": "steps.1.action", "op": "eq", "value": "save_draft"}
])["verdict"])
client.logout()
```

Refresh **Dashboard → Timeline → Agent calls**. The model and tool are children
of the email agent. The illustrative rates yield $0.01 of estimated usage.
When only one token count arrives, the receiver keeps it and marks the
call partial. Complete counts without rates are unpriced. Report usage only on the span that performed the request.

For other exporters configure `POST /v1/traces` with `application/x-protobuf`
or `application/json` (OTLP camelCase fields and hexadecimal identifiers).
Supply both `X-API-KEY` and `Authorization: Bearer <workspace JWT>`.
Never log these values. The helper takes a snapshot of the current credentials.
Flush before logout and recreate the exporter after reauthentication.
This receiver does not implement gRPC, logs or metrics.

TraceVouch keeps span and parent IDs, timing, status, names and selected usage
fields. Use public, static service, model, agent, tool and span names. Never put
secrets in those labels. Message bodies, arguments, links, events, error text
and arbitrary attributes are discarded. An error status marks an execution
error. Other statuses do not prove a rule passed.

The original trace ID becomes the TraceVouch ID. Repeated identical spans are
ignored. Late spans update the stored hierarchy and invalidate stale assertion
results. Recheck after the final flush. Conflicting IDs and cyclic parents
reject the whole batch. Limits are 1 MiB per request before and after gzip,
1,024 spans per request or trace and 100 KiB per normalized trace.
Existing recordings are unaffected. Use a local, trusted exporter only.

## OpenAI Agents SDK

Install with `python -m pip install "./src/sdk[openai-agents]"` from the repo
root. Start the local API. This example uses no provider credentials or model calls.

```python
from agents.tracing import agent_span, function_span, set_trace_processors, trace
from tracevouch_sdk import TraceVouchClient

client = TraceVouchClient()
# Call client.login(email, password) first for your personal workspace.
set_trace_processors([client.openai_agents_processor()])
with trace("Review permissions"):
    with agent_span("Reviewer"):
        with function_span("check_access"):
            pass
```

Configure once at startup in a dedicated process. This **replaces all
process-wide processors**, including the default external exporter. Adding
a processor instead would leave other exporters active. This controls
tracing only. Running an agent with a remote model can still send data and
incur charges.

Use public workflow, agent, model and tool names. TraceVouch omits prompts,
outputs, arguments, metadata and error messages. Generation and response
spans contribute usage when reported. Supply `rates={"model-name": (2, 6)}`
for USD per million input and output tokens. Missing model names appear
as Model. Aggregate turn counters are ignored to avoid double counting.

One synchronous upload occurs when the workflow closes. Unfinished children
are flagged. Failed uploads log a warning without retrying. Shutdown drops
open workflows. Tested with openai-agents 0.30.0.

## LangChain and LangGraph

From the repository root, run `python -m pip install "./src/sdk[langchain]"`
for LangChain Core 1.x or `python -m pip install "./src/sdk[langgraph]"` for
LangGraph 1.x with Core. The base SDK requires neither framework.
Start the local API first. This example runs without a model provider.

```python
from langchain_core.tools import tool
from tracevouch_sdk import TraceVouchClient

client = TraceVouchClient()
# For a personal dashboard, call client.login(email, password) first.

@tool
def check_access(role: str) -> bool:
    """Check a synthetic access rule."""
    return role == "editor"

check_access.invoke("reader", config={"callbacks": [client.langchain_callback()]})
```

For a compiled graph, pass the callback once at the root. The same config
works with `invoke`, `ainvoke` and LangChain agents. Use public, stable names.

```python
handler = client.langgraph_callback(rates={"my-model": (2, 6)})
result = graph.invoke(initial_state, config={
    "run_name": "Review permissions", "callbacks": [handler]
})
```

Rates are optional USD per million input and output tokens keyed by
`ls_model_name` or the model callback name. Missing prices remain unpriced.
TraceVouch records names, parent links, timings, status, exception types and
reported counts. It omits prompts, outputs, graph state, tool arguments and
exception messages. Keep sensitive values out of names. Configure other
tracers separately and disable LangSmith tracing for local-only runs.

Use one handler per workspace. Attach it at the top level so parent events
are visible. Upload happens at root completion and can add latency.
A failed upload logs a warning without retrying. A process that stops before
the root finishes loses the recording. Each graph resume is a new invocation.

## Authentication

The client sends `X-API-KEY` to `http://127.0.0.1:8000` by default. Set `API_TOKEN` in both shells before starting the server and running this example. There is no built-in key.

## Scenario baselines

After reviewing a saved run with verdict `pass` and `matched=True`,
pin it with the authenticated client.

```python
baseline = client.set_scenario_baseline(scenario_id, run_id)
current = client.get_scenario_baseline(scenario_id)
print(current["revision"], current["sha256"])
```

The authenticated endpoint is `/scenarios/{id}/baseline`. GET returns the
saved report or JSON null. PUT accepts `run_id` and, for a replacement,
`previous` with the current run ID. Pass `previous=current["run_id"]` to
`set_scenario_baseline` when replacing. DELETE takes the current `run_id`
as a query parameter via `client.clear_scenario_baseline(scenario_id, run_id)`.
A stale selection or an ineligible run returns HTTP 409. Reload and review
the current selection before trying again.

## Scenario run history

```python
run = client.run_scenario(scenario_id)
recent = client.list_scenario_runs(scenario_id, limit=20, offset=0)
report = client.get_scenario_run(scenario_id, run["run_id"])
for step in report["results"]:
    if not step["matched"]:
        print(step["id"], step["expected"], step["actual"])
```

For saved scenarios, `GET /scenarios/{id}/runs` returns summaries newest
first with a UTC start time, run ID, revision, verdict and matched flag.
The default page size is 20 and the maximum is 100.
`GET /scenarios/{id}/runs/{run_id}` returns the original report including
step results and the saved revision’s SHA-256 digest. Reading history
does not trigger another evaluation. Demo trace generation is separate.

## Scenario revisions

Use the same authenticated client and saved scenario ID.

```python
history = client.list_scenario_revisions(scenario_id, limit=50, offset=0)
snapshot = client.get_scenario_revision(scenario_id, 1)
result = client.run_scenario_revision(scenario_id, 1)
assert result["sha256"] == snapshot["sha256"]
print(result["revision"], result["verdict"], result["matched"])
```

History is newest first, up to 100 entries per page. The authenticated API
provides `GET /scenarios/{id}/revisions`, `GET /scenarios/{id}/revisions/{revision}`
and `POST /scenarios/{id}/revisions/{revision}/run`. The digest identifies the
stored JSON bytes, including the scenario ID. It is not a signature.
To restore a reviewed snapshot, call
`client.update_scenario(scenario_id, snapshot["scenario"])`. This saves a
new revision if the content differs. Scenario deletion also removes history.

## Stored scenarios

Both `client.list_traces()` and `client.list_scenarios()` follow cursor pages automatically. A limit caps the total results. An optional offset skips rows only at the start. For manual paging, call `client.list_my_traces(limit=20)` or `client.list_my_scenarios(limit=20)`, then pass `cursor=page["next_cursor"]` to the same method until the cursor is null. Start again to include newer records. Upgrade the API and SDK together for multi-page lists.

Use `client.list_scenarios()`, `client.create_scenario(name, description, steps)`, `client.update_scenario(id, payload)`, `client.run_scenario(id)` and `client.delete_scenario(id)`. Each step needs an expected_verdict of pass, fail or unknown. Updates replace the full scenario. Run returns the observed verdict and a separate matched flag.
