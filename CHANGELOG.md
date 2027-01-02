# Changelog

## v0.3.5 – Unreleased

- Duplicate imports revalidate before saving and preserve the preview on failure. Copy IDs fit within the original trace size.
- SDK checks require package code and license files. CI installs both distributions in separate environments.

## v0.3.4 – 2027-01-02

- The pricing page distinguishes free GitHub installation from proposed Solo and Team hosting plans. Neither hosted plan is available for purchase.
- If an imported trace ID already exists, choose **Import as new trace** to save a separate copy without overwriting the original.
- The daily trial now follows the email and publishing examples. The README includes a dashboard preview and walkthrough.
- CI builds the SDK source archive and wheel and checks their metadata and checksums. Updated GitHub Actions across both workflows.

## v0.3.3 – 2026-12-31

- The importer explains the 1 MiB file limit and the 100 KiB processed trace limit, including timestamps. Oversized traces now include guidance on reducing their size.
- The release check verifies the SDK name and version inside both archives alongside their SHA256 checksums.

## v0.3.2 – 2026-12-31

- Added verdict icons and highlighted the trace shown in the dashboard preview. Fixed header overlap on narrow screens.
- Moved revision and run history into the scenario toolbar. Kept the save status and step count visible on mobile.
- Added an ordered action list and expandable JSON to the trace preview. After saving, the importer now offers another import instead of a disabled save button.
- Added browser checks for the action list, JSON disclosure, post-save controls and mobile header spacing.

## v0.3.1 – 2026-12-30

- Removed stale SDK hashes from the release notes. Use the SHA256SUMS file attached to the same GitHub release as the packages.
- Added CI checks for matching versions, package names and checksum links. Maintainers can verify both SDK artifacts against the manifest before upload and after download.
- No API, database or runtime behavior changes from v0.3.0.

## v0.3.0 – 2026-12-30

### Recording and analysis

- Record Python agents and tools with decorators. Follow delegated work through parent spans and inspect timing, agent versions and tool outcomes in the timeline.
- Ingest OpenTelemetry traces over HTTP and capture runs through optional LangChain, LangGraph and OpenAI Agents SDK integrations.
- Review monthly token counts and estimated costs by agent and model. Set budget warnings, identify incomplete usage and inspect simulated demo usage separately from budget totals.

### Regression testing and review

- Build assertions visually, inspect every forbidden call and distinguish incomplete or masked evidence from a passing check.
- Compare related recordings, review scenario revisions and run history, and export offline HTML reports. Check the trace revision before saving results.
- Keep dashboard details aligned with filtered results, preserve filters on return and recover after a failed preview. Browse traces and scenarios with stable cursors.
- Try guided examples and preview JSON or CSV samples with the selected file reflected in the browser’s file picker.

### Security and upgrade

- Configure a private `API_TOKEN` before startup. Protected endpoints reject missing configuration. Trace deletion requires a signed-in session and the current revision.
- Improve sensitive-field masking during capture, import, storage and export. Account deletion revokes sessions and removes personal workspace records.
- Upgrade the SDK and server together for paginated lists. See [local deployment](DEPLOY.md) and the [API changes](docs/API_SPECIFICATION.md).

## v0.2.1 – 2026-12-26

### Workspace and website

- Highlight failed traces on the dashboard and clarify how the scenario editor checks recorded steps.
- Show the file size limit before import and make validation results easier to spot.
- Simplify login and signup guidance. Shorten page transitions to avoid overlapping text.
- Show the failed tool call in a sample timeline and clarify when replay uses API credits.

### Installation and checks

- Allow up to 30 seconds for the login redirect during browser checks on slower machines.
- Install the accessibility test engine with the frontend lockfile and document the Windows and extended smoke commands.
- Lint frontend source and configuration even when the checkout sits inside an ignored directory.
- Keep the theme script synchronous and serve it directly from the public directory in both Vite builds.
- Install locked browser dependencies before Compose starts to avoid mount permissions errors in CI.

### SDK

- Align the Python package version with the app. The SDK API and dependencies are unchanged from v0.2.0.

## v0.2.0 – 2026-12-26

### TraceVouch naming and upgrade

- Renamed the project, repository and Python SDK to TraceVouch. Install the distribution `tracevouch-sdk` and import `TraceVouchClient` from `tracevouch_sdk`.
- Refreshed sign-up, login, dashboard and scenario editing with responsive layouts and reduced-motion support.

### Test and replay local agent runs

- Sign up and log in to separate user workspaces. API clients can use the Python SDK with an API key.
- Review outcomes on the dashboard and inspect each tool call in the execution timeline.
- Import JSON and CSV traces, validate before saving and turn traces into editable scenarios. Run scenarios in batches or transfer them as JSON.
- Run the API and frontend together with Docker Compose. CI builds the Docker image and checks startup and API requests.

### Security and distribution

- Added frontend and API content security policies, authentication rate limits, expiring JWTs and session revocation on logout.
- Bundled license references in `LICENSES/`, recorded third-party attribution in `THIRD_PARTY_NOTICES.md` and added a dependency license check to CI.
- Built the MIT-licensed Python SDK as a wheel and source distribution for Python 3.10+ with HTTPX 0.27+.

### Performance and reliability

- Lazy-loaded workspace routes. Earlier local production Lighthouse runs scored 99 on Home and 100 on the populated dashboard. Results vary by device.
- Fixed intermittent trace-import checks with labelled file inputs and an explicit wait for validation readiness.
- Added authenticated Edge smoke checks for demo verdicts, replay and downloads. Run `bash scripts/local_smoke_test.sh --themes --edge` with Edge installed and ports 8000 and 5173 free.
- Derived the token type from the configured authentication scheme, preserving the `bearer` response and resolving a Bandit false positive.

### Local use

Keep both services on loopback. Set a private `API_TOKEN` before starting the API. SQLite files, exports and backups are unencrypted.

## v0.1.3 – Public Website & SEO

- Added Home, Features, Pricing, About and Contact pages with an interactive example trace.
- Shared the TraceVouch mark, persistent dark mode and responsive layouts across the website and dashboard.
- Added reduced-motion support, short transitions and mobile navigation.
- Generated page-specific social previews, canonical URLs, robots.txt and a sitemap.
- Added optional email drafts with a public GitHub Issues fallback.
- Added GitHub Pages builds and browser checks for every website release.

## v0.1.2 – Polish & Dark-Mode

- Added a light/dark toggle with system defaults and a saved preference.
- Added short page and input entrances, card hover lifts and reduced-motion support.
- Improved keyboard focus, contrast, live feedback and accessible validation labels.
- Adjusted the mobile dashboard grid, scenario toolbar and scrolling CSV preview.

## [0.1.1] - 2024-12-22

- CI verifies authenticated E2E requests, dependency audits and container startup.
- Docker runs the API as a non-root user and retries startup probes.
- SDK packaging supports local wheels and authenticated requests.
- Compose starts the dashboard and API together with persistent trace storage.
- API keys are required for trace and scenario requests. Existing clients must send X-API-KEY.

## v0.1.0 · 2026-12-22
Local preview with deterministic assertions, recorded scenarios, SQLite evidence, SDK, API, replay, baseline CLI, dashboard and downloads. Includes CI configuration and local security tests.

## Foundation · 2026-12-21
Added planning documents, Git foundation, FastAPI health route, Vite status page, Tailwind v4 integration, dependency snapshots and smoke tests.
