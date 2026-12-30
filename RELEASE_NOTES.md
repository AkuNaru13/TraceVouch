# TraceVouch v0.3.0 — Follow a decision across agents

An email agent says “Done.” Did it save the draft or send it? Open the email demo to see the actual tool call, the rule it broke and the step where it happened. The demo uses synthetic data and sends no email.

[SDK build commit `0e04b7b`](https://github.com/AkuNaru13/TraceVouch/commit/0e04b7b7432db442b77b2b39085ddfe48169cef5) · [SDK build CI run](https://github.com/AkuNaru13/TraceVouch/actions/runs/52720286224)

## What changed

- **Record a run.** Use `@client.record()` and `@client.tool()` in Python, send OpenTelemetry traces over HTTP, or connect LangChain, LangGraph or the OpenAI Agents SDK. Follow parent and child calls in the timeline.
- **Check the evidence.** Build assertions visually and inspect every forbidden action. Missing or masked evidence can produce an unknown verdict. Compare related runs, review scenario history and share an offline HTML report.
- **Track usage.** See token counts and estimated costs by agent and model. Budget warnings use the rates you supply. Demo usage is shown separately and never triggers spending alerts.
- **Review larger workspaces.** Search across pages, return to the same filtered dashboard and preview JSON or CSV samples before saving.
- **Read demo results in place.** The latest verdict appears beside the run controls. Expand **Demo usage** for simulated token counts and costs by agent. The guide collapses after a run.

## Privacy and maintenance

- The workspace header keeps your email out of view until you open **Account**. The app clears old email-based guide preferences and removes the current guide preference when you log out.
- The frontend lockfile updates the ESLint dependency `minimatch` to 11.0.31 to address [GHSA-p9q2-3w37-w9wr](https://github.com/advisories/GHSA-p9q2-3w37-w9wr). Run `npm --prefix frontend ci` to install the locked versions.

## Upgrading from v0.2.1

1. Stop the old installation and [copy the complete workspace](https://github.com/AkuNaru13/TraceVouch/blob/0e04b7b7432db442b77b2b39085ddfe48169cef5/DEPLOY.md#upgrade-from-v021), including every user database or the Compose volume. Keep the original for rollback. Use Python 3.13 and Node.js 22.12+ for the application. From the new source folder, run `python -m pip install -r requirements.txt` and `npm --prefix frontend ci`.
2. Set a private `API_TOKEN` in the ignored root `.env` before starting the server. Use at least 32 random printable ASCII characters without spaces. Provide the same key to the browser and SDK. Protected endpoints return HTTP 503 when the server key is missing.
3. Upgrade the server and SDK together. List methods now follow cursor pages automatically. Use a limit for smaller results. Deleting a trace requires a signed-in session and its current revision.

After upgrading, sign in with your existing account. Check a historical verdict and a saved scenario, then run a demo and restart the app to confirm the new trace persists. The automated upgrade rehearsal verified this sequence and rollback on a copy of a synthetic SQLite workspace.

Keep the app on loopback. Local databases, backups and exports are unencrypted. Review reports for sensitive information before sharing.

[Setup instructions](https://github.com/AkuNaru13/TraceVouch/blob/0e04b7b7432db442b77b2b39085ddfe48169cef5/DEPLOY.md) · [API changes](https://github.com/AkuNaru13/TraceVouch/blob/0e04b7b7432db442b77b2b39085ddfe48169cef5/docs/API_SPECIFICATION.md) · [SDK examples](https://github.com/AkuNaru13/TraceVouch/blob/0e04b7b7432db442b77b2b39085ddfe48169cef5/src/sdk/README.md)

## Verify and install the SDK

The SDK supports Python 3.10+ and requires HTTPX 0.27 or later. Download the wheel, source archive and `SHA256SUMS` to one directory. Verify both files before installing.

```sh
sha256sum -c SHA256SUMS
python -m pip install ./tracevouch_sdk-0.3.0-py3-none-any.whl
python -c "from tracevouch_sdk import TraceVouchClient"
```

On Windows, compare `Get-FileHash -Algorithm SHA256 .\tracevouch_sdk-0.3.0*` with `Get-Content .\SHA256SUMS` before running the Python commands. To build from source, install `./tracevouch_sdk-0.3.0.tar.gz` instead of the wheel.

### SDK checksums

```text
2049c879f818020bc32b1a2a65dfc5e1940afdfdf001cdba9a7fb567be9466fe  tracevouch_sdk-0.3.0-py3-none-any.whl
87543d139a270e61a9f8a1318a74c9d2112f05ce4a083c294d2f16078b0edc80  tracevouch_sdk-0.3.0.tar.gz
```

[Changes through the SDK build](https://github.com/AkuNaru13/TraceVouch/compare/v0.2.1...0e04b7b7432db442b77b2b39085ddfe48169cef5)
