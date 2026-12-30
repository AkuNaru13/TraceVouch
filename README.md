# <img src="frontend/src/assets/logo/tracevouch.svg" width="40" alt=""> TraceVouch · v0.3.1

[![CI](https://img.shields.io/github/actions/workflow/status/AkuNaru13/TraceVouch/ci.yml?branch=main&label=CI)](https://github.com/AkuNaru13/TraceVouch/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.13-blue)
[![Docker build and CI](https://img.shields.io/github/actions/workflow/status/AkuNaru13/TraceVouch/ci.yml?branch=main&label=Docker%20build)](https://github.com/AkuNaru13/TraceVouch/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
![Made with TraceVouch](https://img.shields.io/badge/Made%20with-TraceVouch-0f172a)

[![Backend](https://img.shields.io/github/actions/workflow/status/AkuNaru13/TraceVouch/ci.yml?branch=main&logo=githubactions&label=backend)](https://github.com/AkuNaru13/TraceVouch/actions/workflows/ci.yml)
[![Frontend](https://img.shields.io/github/actions/workflow/status/AkuNaru13/TraceVouch/ci.yml?branch=main&logo=githubactions&label=frontend)](https://github.com/AkuNaru13/TraceVouch/actions/workflows/ci.yml)
[![Integration E2E](https://img.shields.io/github/actions/workflow/status/AkuNaru13/TraceVouch/ci.yml?branch=main&logo=githubactions&label=integration_e2e)](https://github.com/AkuNaru13/TraceVouch/actions/workflows/ci.yml)
[![Coverage](docs/coverage-badge.svg)](scripts/coverage.sh)
[![Docker image size](https://img.shields.io/badge/API_image-47_MB-blue?logo=docker)](Dockerfile)

The job badges share the main workflow status. Open the run for individual results. Coverage and image size are release snapshots.

See [contribution instructions](CONTRIBUTING.md).

Test recorded agent actions locally. Check whether an email agent saved a draft or sent it, inspect the evidence behind a verdict, replay the recorded steps and export JSON, CSV or an offline HTML report.

## Daily trial guide

1. [Configure a private API_TOKEN](DEPLOY.md#quick-start) and run `make up` with Docker or use the [native instructions](DEPLOY.md). Open [TraceVouch](http://localhost:5173) and choose **Create local account** to register locally.
2. Record a synthetic run or start with `frontend/public/sample.json`. Open **Import trace**, validate the file, choose **Save validated trace**. Use a fresh trace ID for subsequent days.
3. Choose **Create Scenario from Trace**. Drag the step handle or use the arrow buttons to reorder. Save and run the scenario. **Duplicate scenario** creates an unsaved copy for the next comparison.
4. On the dashboard, open a verdict for its rules, then choose **Timeline**. Scrub the timeline and export a PNG on desktop, or swipe between steps on mobile.
5. Stop both services before running `bash scripts/local_smoke_test.sh` each day. This uses temporary data. Note the date, trace ID and unexpected verdicts in your private trial log.

## Trace timeline

Choose **Timeline** to inspect a recording. The page address is `/timeline/<id>`. The first failing step opens automatically. Compare expected and actual values, then select another step, swipe or use the slider. Export PNG saves the visible group of up to ten steps. Press Escape to return.

Depth and motion apply to the interface. Reduced motion keeps the selection highlight without moving panels.

After SDK login, `client.get_scene_data(trace_id="email-sent")` calls
`GET /traces/{id}/visualize` with the API key and bearer token. Replace
the example ID with a trace in your own workspace. POST remains supported.

## Agent versions

[Label new SDK recordings](src/sdk/README.md#agent-versions) with a public
build ID or release number. When a version is present, use **All agent
versions** on the dashboard to narrow the trace list and verdict counts.
Search and verdict filters apply within that selection. **Unversioned** includes
older traces without a recognized label. The selection does not change
workspace spending totals.

In **Compare**, choose a baseline and candidate by version and trace ID.
The verdict compares steps and final responses. A version change alone does not fail a comparison.
The version also appears on trace details, timelines and offline HTML reports.

## Capture profiles

[Select Boolean tool results](src/sdk/README.md#capture-profiles) to check
decisions such as approval without storing the underlying document. Open a
trace or timeline step to see the profile, recorded flags and unavailable
fields. Only enable flags that are safe to retain.

## Checking a draft-only agent

The email demo checks the tool sequence, the final tool's completion flag
and error, and every recorded step for a forbidden send. To add the last
check in **Create assertion**, select **Action is forbidden** and enter
`send_email`. The API rule is
`{"op":"forbidden_action","path":"steps.*.action","value":"send_email"}`.
Names match exactly. A recorded match fails even in a partial trace.
A pass requires a nonempty, complete recording with named actions and
`metadata.completed` set to true by the recorder. Otherwise absence is
unknown. This cannot establish what happened outside the recording.

For text fields use **Matches regex**. For **Field is missing**, enter a
path such as `steps.0.observation.approved`. Indexes start at zero.
An absent parent cannot establish that the field is missing.

## Why an assertion is unknown

Open a trace to see the field path and suggested next step. A missing
approval field means the recording cannot establish whether approval
happened. Check the path or capture an approval flag. For masked data,
use a non-sensitive signal instead of recording secrets.

New unknown assertion results include `evidence.reason` and
`evidence.guidance` in the API and SDK. Use the reason code in automation.

| Reason | What to check |
| --- | --- |
| `missing_step`, `missing_field`, `invalid_path` | Step ID, field path and recording coverage |
| `incomplete_execution` | Wait for background tools or missing parent spans and evaluate the complete recording |
| `missing_parent` | Verify the containing step or object exists before checking its child |
| `not_captured` | Profile selection and Boolean return type |
| `redacted` | Masked values, including nested fields in object comparisons |
| `missing_expected`, `unsupported_operator`, `type_mismatch` | Rule value, operator and input types |
| `invalid_pattern`, `pattern_too_long`, `pattern_limit` | Regex syntax, 256-character cap and execution limits |

A `missing` check passes only when the final field is absent from a resolved
container and there is no known execution gap. A present field, including
`false` or `null`, fails that check. Traversing through a scalar such as
`approved.extra` when `approved` is false yields `invalid_path`.

A recording with `metadata.completed=false`, running or unfinished spans,
or a missing span parent cannot earn an overall pass. If every recorded
check passes, the result carries a top-level `incomplete_execution` reason
and guidance. Directly observed failures still fail. Older traces without
coverage markers retain the usual rules. Rerun saved checks to apply this policy.

An unknown assertion still takes precedence over a failure in the overall
verdict. Review individual failures too. Rerun older checks for reason codes.

## Offline trace reports

Open a trace and select **↓ HTML** next to JSON and CSV. Open the downloaded
file in a browser without signing in or running TraceVouch. Print it or use
the browser’s **Save as PDF** option. The report is a snapshot of the displayed
trace, so download a new copy after rerunning checks.

It shows the trace name and ID, export time, verdict, assertion paths and
statuses, agents and action labels. It omits assertion values, structured
action payloads, observations, error messages, metadata and final responses.
Review names, paths and free-text actions for sensitive information before
sharing. The file is unencrypted and anyone with a copy can read it.

## Sensitive data and exports

TraceVouch masks values under sensitive JSON keys in traces, scenarios,
assertions and structured CSV cells. Matching ignores case and separators.
Header objects such as `{"name":"Authorization","value":"..."}` are also
masked, including key/value and name/values variants. Sensitive name/value
pairs in header arrays receive the same protection. For example, `apiKey`, `API_KEY` and `X-Api-Key` all become
`[REDACTED]` at the value. The same rule covers passwords, passphrases,
tokens, authorization, credentials, cookies, sessions, access keys,
private keys and secrets. A string containing a JSON object or array with
sensitive values is masked as a whole. Broad matches can hide benign fields.

The SDK masks structured payloads before sending them. Browser imports go
to the local API for masking. Review free text, labels, identifiers, URLs,
malformed JSON and screenshots manually. Never include real credentials
in fixtures. Key-based masking cannot detect every secret.

Older records are filtered when read. A stored assertion result that would
expose protected values is withheld. Review the trace and rerun the check.
Existing SQLite files, backups, baseline files and previous exports are
not scrubbed in place. Treat those files as sensitive.

## Trace import

Open [Import trace](http://localhost:5173/import), select JSON or CSV and choose a UTF-8 file. **Validate only – don’t save** is on by default. Validate sends data to the local authenticated API. Inspect the masked preview and row errors, then choose one of these actions.

- **Discard preview** clears the selected file and report without deleting saved data.
- **Create Scenario from Trace** opens an unsaved draft. Save explicitly before running it. No trace upload is required.
- Clear the checkbox and select **Save trace** to persist a validated recording. Reusing a trace ID returns a conflict. Validation checks content without querying the database.

Try the [sample JSON](frontend/public/sample.json). CSV accepts these five columns in order, with or without the header.

```csv
step_id,agent_name,action,observation,expected_verdict
,Publishing,"Load page, then render",pass,pass
publish,Publishing,Publish page,fail,pass
```

Blank IDs receive UUIDs. Other columns are required. Use unique IDs and pass, fail or unknown. Error numbers count data records starting at one. Invalid rows block saving the entire file. Expectations are stored in metadata and copied to individual draft steps. CSV has no final response. JSON objects or arrays in CSV action and observation cells receive the same key-based masking as JSON traces. Check free text manually before sending. The API caps requests at 1 MiB and normalized traces at 100 KiB.

Authenticated `POST /traces/validate` accepts a trace and returns `valid`, `redacted` and `errors`. For CSV, use `POST /traces/validate?csv=true` with `{"csv_text":"..."}` for additional row counts. The SDK CSV method checks rows offline. It does not upload or enforce the aggregate server limit.

```python
import json
import os
from pathlib import Path
from tracevouch_sdk import TraceVouchClient

client = TraceVouchClient(api_key=os.environ["API_TOKEN"])
trace = json.loads(Path("frontend/public/sample.json").read_text())
print(client.validate_trace(trace)["valid"])
print(client.import_trace_csv(",Publishing,Load page,pass,pass"))
```

## Trace regression comparisons

The **Compare** page and CLI regression command use the same evaluator.
The authenticated endpoint `GET /traces/{baseline_id}/compare/{candidate_id}`
reads both traces in one SQLite snapshot and returns the comparison with
`baseline_revision` and `candidate_revision`. The evaluator applies
key-based masking to both inputs before comparing. Review free text for
sensitive content before recording it.

- Recorder-generated `observation.duration_ms` is ignored when it mirrors
  the linked span's duration and the observation has a Boolean `completed`
  flag. Nested and unlinked durations still count. To enforce a latency
  limit, run an explicit assertion such as
  `{"path":"steps.0.observation.duration_ms","op":"lt","value":1000}`.
- When both recordings use OTLP, the comparison matches span kind, agent,
  operation, ancestor path and occurrence. Original IDs remain available as
  `baseline_id` and `candidate_id`. Distinct simultaneous calls use stable
  ordering. Repeated identical siblings with the same start time or an
  unresolved span tree produce `unknown` with `ambiguous_alignment`.
- A masked step field or final response is unknown even if both sides display
  the same redaction marker. Other fields retain their individual verdicts.
- An incomplete recording or empty pair cannot pass. Review the comparison’s
  `reasons` and `steps` for known differences alongside missing evidence.
- The CLI regression command exits 0 for pass, 1 for fail and 2 for unknown.
- Scenario run baselines compare stored step verdicts separately. They do
  not contain the original tool payloads or final responses.

## Scenario baselines

In **Scenarios → Run history**, select a passing run that matched every
expectation and choose **Set as baseline**. Select another run to see
added, removed or reordered step IDs and changes to expected and observed
verdicts. Across revisions, check whether expectations changed before
treating a difference as a regression. This comparison does not inspect
tool payloads or execute the agent.

Each saved scenario has one optional baseline per workspace. New runs
never replace it automatically. Choose **Replace baseline** on another
eligible run or **Clear baseline** to remove the selection while keeping
the history. Deleting the scenario removes its baseline. CLI trace
baselines remain separate. [Python examples](src/sdk/README.md#scenario-baselines)

## Scenario run history

Open a saved scenario and select **Run history**. Choose a run to see
the revision, timestamp and each step’s expected and observed verdicts.
A match means the observation agreed with the expectation. An expected
failure or unknown can match without passing. Opening a result leaves
the editor unchanged and never executes a tool.

History starts with the first run after this upgrade. Individual runs,
revision reruns and batches of saved scenarios are recorded in the local
workspace. A batch containing an unknown scenario saves no runs. Reports
keep step IDs and verdicts without duplicating input or observation payloads.
There is no automatic expiry. Deleting a scenario removes its revisions and
run history from the active database. Backups are separate.
[Read historical results from Python](src/sdk/README.md#scenario-run-history).

## Scenario revisions

Open a saved scenario and select **Revision history**. Choose a revision to
inspect its recorded steps or use **Run revision** to check its expectations
without saving or executing tools. To restore it, finish or undo existing
edits, choose **Load into editor**, review the draft and select **Save**.
The standard **Run** button also saves edited drafts before checking them.

The editor checks the saved revision before updating, deleting or running
a scenario. If another tab changes it, export your unsaved draft, reload
and review the latest steps. A conflict anywhere in a batch cancels the
entire batch. Check both columns in the results. An observed pass can still
be a mismatch when the scenario expected a failure.

API clients can request `GET /scenarios?with_revision=true` to receive
`{scenario, revision}` entries. Send `?expected_revision=N` on update,
delete or run. A guarded update returns the same pair. For batch runs,
send `revisions` alongside `ids` with one revision number per selected ID.
A stale revision returns HTTP 409. Calls without revision checks retain
their previous behavior.

Existing scenarios start at revision 1. Changes archive the previous saved
content in the workspace database. Identical saves do not add revisions.
Old versions can retain earlier text even after you edit it. Deleting a
scenario removes all its revisions from the active database. Existing
backups remain separate. JSON exports contain only the selected scenario
content. See [SDK examples](src/sdk/README.md#scenario-revisions).

## Interactive scenario editor

Open [Scenarios](http://localhost:5173/scenarios). The toolbar lets you **Run**, **Save**, **Delete**, **Export JSON** and **Import JSON**. Save validates the draft before creating or updating it. Run saves changes first. Delete permanently removes the saved scenario after confirmation. A banner and navigation prompt help prevent losing unsaved edits.

- **Ctrl/Cmd+S** saves. **Ctrl/Cmd+Z** undoes an edit. **Ctrl/Cmd+Shift+Z** or **Ctrl/Cmd+Y** redoes it. History keeps up to 100 edits and resets after saving or changing records.
- Select a step with its radio button and press **Delete** to remove the row. The last row stays in place. Text fields keep their normal Delete behavior.
- Select saved scenarios with the checkboxes and choose **Batch Run** for an ordered summary of up to 500 verdicts. Each saved recording uses the same observation checks as a single run.
- **Export JSON** downloads a saved scenario. **Export selected as JSON** downloads all checked scenarios. Both produce an array with steps. Review free text before sharing.
- **Import from JSON** accepts a JSON array up to 1 MiB. Valid entries get fresh IDs. Duplicate names are skipped, including case and surrounding whitespace variants. Rename a modified export to add a copy. Invalid entries show item and field errors.

Install the current SDK with `pip install ./src/sdk` and set `API_TOKEN` in the client shell to the same value as the API.

```python
import os
from tracevouch_sdk import TraceVouchClient

client = TraceVouchClient(api_key=os.environ["API_TOKEN"])
page = client.list_scenarios(limit=20)  # The SDK follows cursor pages automatically.
if page:
    print(client.get_scenario(page[0]["id"]))
    print(client.run_scenarios([s["id"] for s in page]))
```

For an additional ESLint accessibility pass, install isolated development tools with `npm install --prefix build/a11y --ignore-scripts --no-save eslint@9 eslint-plugin-jsx-a11y @typescript-eslint/parser@8`. Then `make lint` includes the editor check alongside Ruff and Oxlint. Inter is served locally under the [SIL Open Font License](frontend/public/fonts/OFL.txt).

### Importing traces and comparing recordings

After [Compose startup](#quick-start-with-docker-compose), open the following local pages. Set `API_TOKEN` in the ignored root `.env` before starting Compose, then enter the same key under **API key** when signing up or logging in.

- [Scenarios](http://localhost:5173/scenarios) lets you add steps, edit IDs, save, run and delete fixtures. Names are unique after trimming and case folding. Saving persists masked JSON in SQLite. Unsaved drafts stay in memory only.
- [Import trace](http://localhost:5173/import) previews JSON or CSV before saving. See [Trace import](#trace-import).
- [Compare](http://localhost:5173/diff) aligns ordinary steps by ID and OpenTelemetry steps by operation and parent context. On complete recordings, added, removed, reordered or changed steps and changed final responses fail. Masked evidence or incomplete recordings make the overall verdict unknown. Create a draft from changed rows and review it before saving.

Run checks recorded observations without executing actions. An error gives fail. A literal verdict or an observation object with a verdict field supplies the observed result. Other evidence is unknown. Unknown takes priority over fail. The separate matched flag reports whether each observed result agrees with its expectation. Running a draft saved from a comparison checks its observations, not a fresh comparison.

## Quick Start with Docker Compose

Install [Docker with Compose v2](https://docs.docker.com/get-docker/) and start Docker. Docker Engine on Linux is a free option. Check Docker Desktop licensing for your organization.

1. Follow the [key setup](DEPLOY.md#quick-start) before starting Compose. Keep the services on loopback.
2. Run `make up` or `docker compose up -d`. For a rebuild and startup checks, run `./scripts/dev-setup.sh`. The first dashboard startup installs packages in a named volume.
3. Open [the dashboard](http://localhost:5173) and enter your private key. Check [health](http://localhost:8000/health) or follow startup with `docker compose logs -f`.
4. Run `make down` or `docker compose down` to stop. Both preserve the database. **`make reset` deletes the Compose volumes, including all stored traces.**

After backend edits run `make build` then `make up`. Frontend edits are mounted directly. With the local Python environment activated, use `make test`, `make lint`, `make audit` or `./scripts/coverage.sh`. Coverage generates an HTML report in `htmlcov/` and a local badge. Live E2E tests use a separate disposable server.

## Docker

Build the API from the repository root. Set a private API_TOKEN in your shell first.

```sh
docker build -t tracevouch:local .
docker run --rm -p 127.0.0.1:8000:8000 -e API_TOKEN -v tracevouch-data:/app/data tracevouch:local
```

The Docker `-e API_TOKEN` flag forwards the environment variable. Use the same key in the SDK. Visit [health](http://127.0.0.1:8000/health) to check startup. The named volume persists SQLite data. CI builds and tests locally on the runner without publishing an image.

For the live integration test, start Uvicorn with a freshly generated `API_TOKEN` exported to both the server and test processes. Run `pytest tests/e2e/test_integration.py -q` against this disposable server. Default pytest discovery excludes live tests.

## Installation

**Dark mode** — run `npm --prefix frontend run dev` with the API running and use the moon or sun button. The first visit follows the OS theme. The theme persists across visits. Sign-in state lasts for the tab session. Inter loads from the bundled font, even offline. Set `API_TOKEN` on the API server, never in the frontend bundle.

For editable SDK development, run `pip install -e ".[sdk]"` from the checkout root.

Install the [MIT-licensed Python SDK](src/sdk/README.md) from this checkout with `pip install ./src/sdk`. Import the client with `from tracevouch_sdk import TraceVouchClient`.

[Record Python agent runs and tool calls](src/sdk/README.md#record-a-python-agent) with `@client.record()` and `@client.tool()`. Use the same client to [track delegated work](src/sdk/README.md#track-delegated-work) in **Timeline → Agent calls**. These decorators require TraceVouch SDK 0.3.0 or later. Upgrade the API and SDK together.

### OpenAI Agents SDK

[Record a local workflow](src/sdk/README.md#openai-agents-sdk) with agent
handoffs, tool failures and model usage. The example uses synthetic spans
and replaces the SDK’s default exporter.

### LangChain and LangGraph

[Connect a native callback](src/sdk/README.md#langchain-and-langgraph) to see
which node ran each tool, where a run failed and how many tokens each model
reported. The SDK sends one recording per top-level invocation to the local API.

### OpenTelemetry traces

Send OTLP/HTTP traces to `http://127.0.0.1:8000/v1/traces` after signing in.
[Connect the Python exporter](src/sdk/README.md#export-opentelemetry-traces)
to see agent handoffs, tool calls, models and token usage in the same workspace
as SDK recordings. Use either instrumentation path for a given run to avoid
duplicate recordings. The local receiver accepts JSON or binary Protobuf
with optional gzip compression. No external collector or hosted service is required.

When new spans change a trace, TraceVouch clears the old verdict. If the
trace changes while you check it, reload and review the updated steps before
running checks again. The [SDK](src/sdk/README.md#check-a-reviewed-trace)
can also detect changes since you opened a trace.

### Dashboard history

The dashboard shows 20 trace summaries per page. Search and version filters
apply across the workspace. Verdict counts reflect the search and version
before you choose a verdict. Open a recording or its rule breakdown for
evidence. Use **Load older traces** in Compare to extend the selectors.
The signed-in `GET /dashboard/traces` endpoint accepts `q`, `version`,
`verdict`, `cursor` and `limit` (1–100). Pass the returned `next_cursor` as
`cursor` with unchanged filters until it is null. This keeps newer inserts
out of the current pages. Edits and deletions can still affect results.
**Refresh** loads new recordings and updates usage. Legacy `offset` paging
can shift during inserts. SDK history still returns full
recordings. Monthly usage uses an index on the UTC save month.

### Token usage and cost estimates

Expand **Demo usage** to inspect simulated calls by agent. Built-in demo estimates appear in `GET /usage` under `demo` and never count toward workspace or agent budgets.

Open **Dashboard → Usage and budgets** to review monthly input and output
tokens, estimated USD costs and unpriced calls by agent or model. Configure
warning thresholds for the workspace or individual agents. [Report model
usage from Python](src/sdk/README.md#measure-usage-and-spending) with
`client.record_usage()`. Rates are caller supplied. Alerts do not enforce
a spending cap.

**Partial data** means some token counts are missing. Reported tokens
still count, and supplied rates price the known portion. Missing counts
appear as unknown. Calls with both counts but no prices are unpriced.
Either gap prevents a budget from showing **Below threshold**. If known
costs already trigger **Warning** or **Budget reached**, the alert remains
visible. Review skipped recordings before relying on the totals.

## Security

Use synthetic data on a trusted machine. Set a private `API_TOKEN` before starting the server and provide the same key to the client. Signed-in sessions expire after one hour and logout revokes the session in SQLite. Database files, backups and exports are unencrypted. Keep HTTP bound to loopback. The mandatory local budget is **₹0**.

Review the [threat model and incident response](SECURITY.md), [security and compliance report](SECURITY_COMPLIANCE_REPORT.md) and [disclaimer](DISCLAIMER.md) before distribution.

- New passwords require at least 8 characters, no whitespace and at most 72 UTF-8 bytes. Registration uses bcrypt cost 12. Login still accepts existing passphrases with spaces.
- SQLite counts API-key-authorized registration and login attempts separately per client IP in fixed 60-second windows. Registration allows 5 attempts and login allows 10. A shared proxy can pool clients under one IP. Wait for the HTTP 429 `Retry-After` interval before retrying.
- API responses deny framing, prevent MIME sniffing and use `strict-origin-when-cross-origin`. The CSP restricts connections and forms to the same origin, blocks objects and permits self-hosted scripts by default. Interactive Swagger is disabled. Fetch `/openapi.json` with your API key.
- Run `python scripts/audit.py` and `npm --prefix frontend audit --audit-level=high`. CI reports lower severities and blocks high or critical findings. Unclassified Python findings also block the build.

## Authentication

Send the X-API-KEY header for all trace and scenario requests, including reads and replay. Health remains public. Missing or incorrect keys return 401. Without a configured server key, protected routes return 503.

Set a private API_TOKEN before starting Uvicorn and restart after changes. Use at least 32 random printable ASCII characters without whitespace. See [local setup](DEPLOY.md#quick-start).

The SDK reads API_TOKEN from the environment. Alternatively use `TraceVouchClient(api_key=os.environ["API_TOKEN"])` with os imported and the variable set in the client shell. Open [Sign up](http://127.0.0.1:5173/signup) to create a local account. The browser keeps the key and one-hour bearer token in tab-scoped session storage, accessible to JavaScript. Log out to revoke that session. A restart invalidates tokens unless you provide a stable random `JWT_SECRET` of at least 32 bytes. Keep the app on loopback.

API-key-only SDK calls use the original shared database. Sign in before uploading to see traces in your personal dashboard.

```python
client.login(email, password)  # or client.signup(email, password) once
try:
    print(client.get_me())
    print(client.list_my_traces(limit=20, offset=0))
    print(client.list_my_scenarios())
finally:
    client.logout()
```

Back up the entire data directory while stopped, including the main database and every user workspace. See [local QA](CHECKLIST.md).

Current incremental spend: ₹0. No paid services or registries are used.

## Windows quickstart

Upgrading an existing installation? [Preserve your workspaces first](DEPLOY.md#upgrade-from-v021).

Use Python 3.13 and Node 22.12+ in PowerShell. [Generate a private key](DEPLOY.md#quick-start) and save it as `API_TOKEN` in the ignored root `.env`. Install from the project root.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
.\.venv\Scripts\Activate.ps1
```

Start the API in that shell. If activation is disabled, use the virtual environment's python.exe directly.

```powershell
python -m uvicorn src.api.main:app --env-file .env --no-proxy-headers --host 127.0.0.1 --port 8000 --reload --reload-dir src
```

In a second terminal run these commands from the project root.

```powershell
cd frontend
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

Open the [dashboard](http://127.0.0.1:5173/). Sign up with your installation key or log in to the existing account. Choose an email, publishing or coding agent example and press Run demo. Each stores a new synthetic trace. Inspect assertions, replay the timeline and download either format. Refresh to include SDK uploads made under the same account. Stop each process with Ctrl+C.

## Test and compare

Run from the root in the activated environment.

```powershell
python -m pytest
ruff check .
npm --prefix frontend run lint
npm --prefix frontend run build
python -m src.cli create-baseline frontend/public/sample.json
python -m src.cli list-baselines
python -m src.cli regression email-sent frontend/public/sample.json
```

Create each baseline once. For standalone SDK examples or the Edge check, activate the Python environment in another terminal at the project root. Uvicorn reads `.env` for its process only. In PowerShell, enter the same key at the private prompt.

```powershell
$env:API_TOKEN = [System.Net.NetworkCredential]::new("", (Read-Host "API key" -AsSecureString)).Password
python scripts/check_ui.py
```

The Edge check requires both servers and Edge installed. It creates and removes its own synthetic account. Clear the key with `Remove-Item Env:API_TOKEN` when finished. For SDK uploads see [examples](src/sdk/README.md).

## Architecture and limits

[Architecture diagram](docs/ARCHITECTURE.md#runtime-diagram)

React and Vite proxy /api to loopback FastAPI. The Python core validates and masks JSON, evaluates ordered rules and stores traces in SQLite. The CLI compares local fixtures without the servers. Replay returns recorded observations and never calls real tools. Production hosting of the built UI needs an equivalent proxy.

The mandatory incremental budget is **₹0** on existing hardware. No model keys, subscriptions, cloud storage or paid hosting are required. Package installation needs registry access. Keep GitHub Actions within available free allowances if enabling it later.

Read [security limitations](docs/SECURITY.md), [API](docs/API_SPECIFICATION.md), [trace format](docs/TRACE_SCHEMA.md), [storage](docs/DATABASE_DESIGN.md) and [milestone status](MASTER_PLAN.md). Earlier planning documents describe longer-term goals.

## Local-use trial

Follow the [daily trial](DAILY_DRIVER.md) and [go/no-go checklist](CHECKLIST.md).
Run the [Bash smoke test](scripts/local_smoke_test.sh) or [PowerShell wrapper](scripts/local_smoke_test.ps1)
with ports 8000 and 5173 free. The servers shut down automatically after testing.
For regular use start the services separately. At `/`, signed-out visitors see
the landing page with local signup. Signed-in users see their dashboard.
No mailing list is required. Sessions last one hour. Logout deletes the active
session ID from SQLite. Every token must match a live session, even after restart.

## Next-phase decision menu

- **A — Public distribution.** GitHub hosts the source and SDK artifacts. Production PyPI and container registry publication require separate approval.
- **B — Extended local trial and UI/UX polish.** Add scenarios, record a synthetic demo, refine motion and document shortcuts and batch runs.
- **C — Security and compliance.** Review third-party notices, investigate remaining security risks and prepare a control evidence pack.
- **D — Maintain local-only use.** Keep the archive for daily testing without publishing or adding dependencies.

## Deploy & SEO

Run these commands from the repository root with Node 22 and npm.

```bash
npm ci --prefix frontend
npm --prefix frontend run dev
```

Open [the local landing page](http://127.0.0.1:5173/) in a signed-out tab.
**Create local account** opens local signup. Start the API before submitting.
The Vite entry uses [the shared HTML template](frontend/public/index.html)
for metadata and a full-height hero that also works with JavaScript off.
The interactive demo runs in the browser. No hosted signup service is required.

```bash
curl http://127.0.0.1:5173/robots.txt
curl http://127.0.0.1:5173/sitemap.xml
```

The root [robots.txt](robots.txt) disallows `/auth`. The local [sitemap](sitemap.xml)
lists home and dashboard. The dashboard still requires login.
Open Graph and Twitter metadata appear in the HTML source before React starts.

### Static hosting

- Run `npm --prefix frontend run build` to build the local app in `frontend/dist`.
  It uses the API for signed-in features. Build it first if building both targets.
- Run `npm run build` from the repository root to create the public site in
  `frontend/dist/site`. Preview it with `npm --prefix frontend run preview -- --mode website`
  and open the printed URL under `/TraceVouch/`.
- Publish only `frontend/dist/site` on a static host at `/TraceVouch/`. For other
  domains or paths, update the base in `frontend/vite.config.ts` and the canonical
  URL in `frontend/scripts/pages.mjs` together. The site build generates one HTML
  file per public page and a public-only sitemap with absolute URLs.
- The optional GitHub Pages workflow uses GitHub Actions as the Pages source.
  Deployment requires the repository variable `TRACEVOUCH_PAGES` set to `enabled`.
  Pushes to main also run a Lighthouse check with a minimum score of 80.

On the public site, **Create local account** opens the contact form. Set the public
repository variable `TRACEVOUCH_CONTACT_EMAIL` to enable email drafts
(locally, set `VITE_CONTACT_EMAIL` before building). This address is visible
in the bundle. Without an inbox, the form opens a GitHub issue draft. Only
the title is sent to GitHub when the visitor clicks the button. Review it before
posting publicly. No submissions are stored by the site.

## License

Copyright (c) 2026 AkuNaru13. TraceVouch is licensed under the [MIT License](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for component terms and [asset provenance](ASSET_PROVENANCE.md) for artwork and fonts.
