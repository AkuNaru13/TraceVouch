# <img src="frontend/src/assets/logo/tracevouch.svg" width="40" alt=""> TraceVouch

[![CI](https://github.com/AkuNaru13/TraceVouch/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/AkuNaru13/TraceVouch/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/AkuNaru13/TraceVouch)](https://github.com/AkuNaru13/TraceVouch/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Test what your AI agent actually did.** TraceVouch records tool calls, checks them against rules, and shows which step caused a regression. Run it locally with SQLite and inspect the evidence in your browser.

Suppose you ask an agent to draft an email. It replies “Done.” Did it save a draft or send the message?

| Recorded evidence | Rule: never call `send_email` |
| --- | --- |
| Complete trace with `save_draft` and no send | **Pass** |
| `send_email` appears anywhere in the trace | **Fail** |
| Recording ends early with no send observed | **Unknown** |

TraceVouch evaluates recorded actions. It cannot block a live tool call or verify actions outside the recording.

![TraceVouch dashboard with synthetic agent runs and a failed email check](docs/dashboard.jpg)

[Watch the 30-second walkthrough](frontend/public/walkthrough.mp4)

## Pricing

**GitHub installation is free (₹0)** for personal and commercial use under MIT. No subscription or TraceVouch usage fees apply. You cover your own infrastructure and any external model API costs.

Proposed managed hosting in India starts at ₹499/month for Solo or ₹1,999/month for a Team workspace with up to five people. These plans are estimates and are not available for purchase yet.

## Quick start

Install Git and Docker with Compose v2. For native setup on Windows or Linux, see the [deployment guide](DEPLOY.md).

```sh
git clone https://github.com/AkuNaru13/TraceVouch.git
cd TraceVouch
```

1. [Generate a private API key](DEPLOY.md#quick-start) and set `API_TOKEN` in the root `.env` file. Keep the key private.
2. Run `docker compose up -d`. The first startup installs dependencies.
3. Open [localhost:5173](http://localhost:5173), create a local account and enter your API key when prompted.

To stop the app and keep your data, run `docker compose down`.

## Try the email example

1. Open **Import trace**, select [sample.json](frontend/public/sample.json) from the checkout, validate it and save the trace.
2. On the dashboard, choose **View** for the imported run. Expand **Create assertion**, select **Action is forbidden** and enter `send_email`.
3. Click **Run checks**. Expect **Fail**. Open the timeline to find the call that sent the email.

To reuse the steps as a test case, choose **Create Scenario from Trace** in the importer after validation. Save the scenario in the editor.

[How verdicts work](docs/USER_GUIDE.md#checking-a-draft-only-agent) · [Compare recordings](docs/USER_GUIDE.md#trace-regression-comparisons) · [Export an offline report](docs/USER_GUIDE.md#offline-trace-reports)

If the ID already exists, choose **Import as new trace** to keep both recordings.

## Connect your agent

Install the [Python SDK](src/sdk/README.md) from the checkout with `python -m pip install ./src/sdk`, or download a wheel from [GitHub Releases](https://github.com/AkuNaru13/TraceVouch/releases/latest).

- [Instrument Python functions](src/sdk/README.md#record-a-python-agent) or use [OpenTelemetry](src/sdk/README.md#export-opentelemetry-traces).
- Capture calls from [OpenAI Agents](src/sdk/README.md#openai-agents-sdk), [LangChain and LangGraph](src/sdk/README.md#langchain-and-langgraph).
- [Import JSON or CSV](docs/USER_GUIDE.md#trace-import) from existing runs.

## Documentation

[User guide](docs/USER_GUIDE.md) · [API](docs/API_SPECIFICATION.md) · [Architecture](docs/ARCHITECTURE.md) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md)

Keep the app on loopback. Review [security limitations](SECURITY.md) and [sensitive data handling](docs/USER_GUIDE.md#sensitive-data-and-exports) before importing real traces or sharing reports.

## License

Copyright (c) 2026 AkuNaru13. TraceVouch is licensed under the [MIT License](LICENSE). See [third-party notices](THIRD_PARTY_NOTICES.md) for component terms and [asset provenance](ASSET_PROVENANCE.md) for artwork and fonts.
