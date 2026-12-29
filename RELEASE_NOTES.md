# TraceVouch v0.3.0 — Follow a decision across agents

An email agent says “Done.” Did it save the draft or send it? Open the email demo to see the actual tool call, the rule it broke and the step where it happened. The demo uses synthetic data and sends no email.

## What changed

- **Record a run.** Use `@client.record()` and `@client.tool()` in Python, send OpenTelemetry traces over HTTP, or connect LangChain, LangGraph or the OpenAI Agents SDK. Follow parent and child calls in the timeline.
- **Check the evidence.** Build assertions visually and inspect every forbidden action. Missing or masked evidence can produce an unknown verdict. Compare related runs, review scenario history and share an offline HTML report.
- **Track usage.** See token counts and estimated costs by agent and model. Budget warnings use the rates you supply. Demo usage is shown separately and never triggers spending alerts.
- **Review larger workspaces.** Search across pages, return to the same filtered dashboard and preview JSON or CSV samples before saving.

## Upgrading from v0.2.1

1. Stop the old installation and [copy the complete workspace](https://github.com/AkuNaru13/TraceVouch/blob/v0.3.0/DEPLOY.md#upgrade-from-v021), including every user database or the Compose volume. Keep the original for rollback. Use Python 3.13 and Node.js 22.12+ for the application. From the new source folder, run `python -m pip install -r requirements.txt` and `npm --prefix frontend ci`.
2. Set a private `API_TOKEN` in the ignored root `.env` before starting the server. Use at least 32 random printable ASCII characters without spaces. Provide the same key to the browser and SDK. Protected endpoints return HTTP 503 when the server key is missing.
3. Upgrade the server and SDK together. List methods now follow cursor pages automatically. Use a limit for smaller results. Deleting a trace requires a signed-in session and its current revision.

Keep the app on loopback. Local databases, backups and exports are unencrypted. Review reports for sensitive information before sharing.

[Setup instructions](https://github.com/AkuNaru13/TraceVouch/blob/v0.3.0/DEPLOY.md) · [API changes](https://github.com/AkuNaru13/TraceVouch/blob/v0.3.0/docs/API_SPECIFICATION.md) · [SDK examples](https://github.com/AkuNaru13/TraceVouch/blob/v0.3.0/src/sdk/README.md)

## Verify and install the SDK

The SDK supports Python 3.10+ and requires HTTPX 0.27 or later. Download the wheel, source archive and `SHA256SUMS` to one directory. Verify both files before installing.

```sh
sha256sum -c SHA256SUMS
python -m pip install ./tracevouch_sdk-0.3.0-py3-none-any.whl
python -c "from tracevouch_sdk import TraceVouchClient"
```

On Windows, compare `Get-FileHash -Algorithm SHA256 .\tracevouch_sdk-0.3.0*` with `Get-Content .\SHA256SUMS` before running the Python commands. To build from source, install `./tracevouch_sdk-0.3.0.tar.gz` instead of the wheel.

[Full changelog](https://github.com/AkuNaru13/TraceVouch/compare/v0.2.1...v0.3.0)
