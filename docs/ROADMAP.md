# Sequencing
Follow [M0–M12](MILESTONES.md). Move minimal CLI evaluation into M6 to test value before UI investment. M7 is the first pilot candidate. Benchmark a plain pytest solution and the closest open-source alternatives before committing to a full viewer.

At M9 verify that another maintainer can reproduce a finding from a sanitized file alone. If redaction removes too much evidence, prioritize capture profiles and explicit unknown reasons before expanding analytics. After M12 consider one framework adapter based on pilot demand, then static HTML if rendering risks are resolved.

## v0.3.0 local checkpoint

Step 6 follows the [SDK specification](SDK_SPECIFICATION.md) with an optional
[OpenAI Agents tracing processor](../src/sdk/README.md#openai-agents-sdk).
Verified with synthetic spans on SDK 0.30.0, 110 suite tests, one HTTP E2E
test, packaged wheel to workspace usage, lint, production UI build and
the themed browser and Edge smoke checks. No live provider was tested.
Uploads are synchronous and unfinished workflows are lost on shutdown.

Step 7 follows the static HTML item above. The [offline trace report](USER_GUIDE.md#offline-trace-reports)
uses browser text nodes and a restrictive content policy. Exported names,
action strings and paths still require human review. Verified with 110 tests
including optional integrations, lint, production build and the themed Edge
smoke suite. Browser checks covered an offline download at 360 px, inert
markup, no HTTP requests and omission of private fixture values.

Step 8 implements [explicit unknown reasons](USER_GUIDE.md#why-an-assertion-is-unknown)
for deterministic assertions. Comparisons involving masked nested values now
avoid false approvals. Older saved results keep their original evidence until
rerun. Verified with 124 tests, production build, lint, license guard, browser
and Edge smoke checks including a mixed failure and unknown offline report.

Step 9 implements [capture profiles](../src/sdk/README.md#capture-profiles)
for Python tool decorators. Only explicitly selected Boolean results are
eligible. Missing profile signals cannot prove absence. The framework
adapters and manual imports retain their existing policies. Verified with
136 tests including optional integrations, lint, production build, SDK
packaging, wheel import, license guard and browser smoke checks covering
API persistence, assertion reasons, the timeline and authenticated Edge.

Step 10 implements [agent version tracking](USER_GUIDE.md#agent-versions)
from the SDK and UI specifications. A producer-supplied version labels a
whole recording. Dashboard filtering narrows verdict counts, while comparisons
still evaluate steps. Manual imports keep their metadata. Verified 149 tests
with framework extras, lint, frontend build, SDK wheel import, license guard
and a full browser smoke run including version filtering and HTML export.

Step 11 implements [scenario revisions](USER_GUIDE.md#scenario-revisions)
from the architecture and editor specifications. The current version stays
in the scenarios table. SQLite archives the prior snapshot atomically on
change. Earlier edits made before this upgrade cannot be reconstructed.
Verified with 153 tests, lint, production build, SDK packaging, license guard
and themed browser smoke including historical evaluation and restoration.

Step 12 implements [scenario run history](USER_GUIDE.md#scenario-run-history)
from the architecture specification. Reports retain revision identity and
per-step results in the local workspace. Earlier runs cannot be reconstructed.
Verified with 157 tests, lint, production build, SDK packaging and wheel
import, license guard and themed browser smoke including historical mismatch
inspection, authenticated Edge and SQLite backups.

Step 13 implements [scenario baselines](USER_GUIDE.md#scenario-baselines)
from the architecture specification. Users explicitly select passing runs
that match all expectations. Comparisons cover step IDs, order and verdicts,
with a warning across revisions. Verified with 161 tests, lint, production
build, SDK packaging and import, license guard and themed browser smoke
including baseline selection, comparison, clearing, Edge and SQLite backups.

Step 14 fixes incomplete execution and missing-evidence verdicts. Open
children prevent recorder completion. Invalid traversal and missing parents
cannot establish absence. Known gaps prevent an overall pass. Old traces
without coverage markers cannot reveal unrecorded work. Re-evaluate older
results explicitly. Verified 180 tests including framework integrations,
lint, production build, SDK wheel behavior, license checks, OpenTelemetry
parent arrival, offline reports, Edge, themes and SQLite backups.

Step 15 unifies [trace comparisons](USER_GUIDE.md#trace-regression-comparisons)
across the CLI and browser through one Python evaluator. Both inputs are
masked before comparing steps and final responses. Unknown results exit 2.
Scenario verdict histories remain separate. Timing inside observations still
counts as data pending Step 18. Verified with 188 tests, production build,
lint, license guard and themed browser smoke including final-response,
masked-value and removed-step comparisons, Edge and SQLite backups.

Step 16 keeps trace steps and assertion results in one SQLite read snapshot.
A late span that changes the evidence invalidates prior results and blocks
stale writes with HTTP 409. The browser pins checks to the reviewed trace.
[SDK clients can opt in](../src/sdk/README.md#check-a-reviewed-trace).
Five concurrency regression cases passed in the 193-test suite. Lint,
production build, SDK packaging, license checks, themed browser smoke,
authenticated Edge and SQLite backup checks passed locally.

Step 17 protects [reviewed scenario revisions](USER_GUIDE.md#scenario-revisions)
on save, delete, single runs and batches. Stale requests return HTTP 409
and roll back the batch. Batch results distinguish observed verdicts from
expectation matches. Legacy clients must opt into revision checks.
Verified 198 tests including five new regression cases, lint, production
build, license guard and themed smoke with a concurrent SDK edit, Edge
and SQLite backups. Timing comparisons remain scheduled for Step 18.

Step 18 separates mirrored recorder durations from behavioral comparisons.
Explicit latency checks still use the recorded measurements. Two OTLP
traces align by ancestor path, agent, kind, operation and occurrence.
Ambiguous trees return unknown. The comparison page retains original IDs.
See [comparison rules](USER_GUIDE.md#trace-regression-comparisons).
Verified 211 tests including 13 new cases, lint, production build and
license guard. The themed Edge smoke suite passed on the initial matching
implementation. The final suite also covers simultaneous distinct tools.

Step 19 shares [sensitive field masking](USER_GUIDE.md#sensitive-data-and-exports)
between capture profiles, SDK submissions, import, persistence and exports.
Legacy records are filtered on read. Existing files are unchanged. Free
text still requires review. Verified 232 tests including 21 new cases,
lint, license checks, wheel import and masking, sdist contents, themed
browser smoke with a downloaded scenario export, Edge and SQLite backups.

Step 20 preserves partial measurements in OTLP, OpenAI Agents and
LangChain callbacks, including LangGraph. [Usage summaries](USER_GUIDE.md#token-usage-and-cost-estimates)
show known costs and missing counts separately. Unknown costs prevent a
below-threshold status while known warnings and reached limits remain
visible. Older flags cannot recover discarded counts. Verified 245 tests
including 13 new cases, lint, production build, SDK packaging, license
checks and themed browser smoke with partial usage, Edge and SQLite backups.

Step 21 resolves explicit step IDs and path-based timeline findings. Both
sides of a comparison share one SQLite read transaction and carry revision
identifiers. A late-span test commits a replacement between the reads.

Step 22 pages dashboard summaries and filters in SQLite. The 101-trace
fixture checks three summary queries and two full-list queries. The saved
month index bounds the monthly usage scan. Filtering and verdict totals
still inspect matching summaries.

Step 23 adds a mandatory offline framework test gate to the backend CI job.
The local framework suite uses synthetic provider responses. Remote CI
remains unverified until a push is authorized.

Step 24 covers structured header redaction and missing model usage on agent
spans. Compatible OTLP retries can restore previously discarded partial
measurements. Conflicts in retained fields still reject the batch.

Steps 25–27 · Local Ponytail follow-up

- Mask sensitive header pairs in lists. Existing backups remain unchanged.
- Keep pages stable during inserts and refresh spending with trace history.
- Check older results against trace evidence before counting a verdict.
  Save summaries atomically with new results so dashboard reads avoid
  decoding full results. First opening an older database incurs a one-time
  migration. With 2,002 synthetic traces this took 829 ms. Five subsequent
  20-row reads had a median of 5.77 ms with zero full result decodes.

Local verification passed with 264 tests, lint, frontend build, license
checks and browser smoke including authenticated Edge, live pagination,
usage refresh, 30 contrast/viewport checks and SQLite backups. No remote CI.

Step 28 · Local pre-release review

- Hide expected operands for comparisons against partially masked evidence.
  A dictionary key check can still inspect its key. A presence check can
  still establish that a container exists without reading its contents.
- SQLite schema version 2 rechecks cached verdicts against the masked trace.
  Unsafe results are withheld. Raw historical rows and old backups are
  unchanged and should still be treated as sensitive.
- Assign a fresh scenario ID at creation in storage, including when restoring
  a deleted scenario. Use the returned ID for subsequent edits.
- Enable dashboard pagination only when the loaded search, version, verdict
  and cursor match the current selection.

Local verification passed with 268 tests, lint, production build, browser
pagination, authenticated Edge, theme and contrast checks, and SQLite backup
checks. Synthetic data only. No remote CI or publishing.

Step 29 - SDK assertion privacy

Header comparisons now mask sensitive pairs before the SDK sends a rule,
including dotted and bracketed indexes. SQLite schema version 3 rechecks
cached verdicts even when the original header field was absent. Existing
raw records and backups remain sensitive. Verified locally with 271 tests
and lint. No remote CI.

Step 30 - Dashboard search recovery

Only show trace cards and counts for the active request. A local browser
test simulates HTTP 503 after a successful filter and verifies that clearing
the search restores the original cards without retaining the error.
Local checks passed: 271 tests, lint, production build, browser smoke with
Edge, themes and SQLite backup verification. No remote CI.

Pre-release verification for 0.3.0

Use fixed SQLite queries for scenarios and dashboard history and DOM nodes
for report metadata. Local checks passed with 271 tests, Edge, themes,
website checks, both frontend builds, dependency audits, license checks,
Bandit and five local Semgrep rules. These checks cover synthetic data and
do not certify production readiness. Release versioning remains separate.

Workspace UI verification

Grouped dashboard guidance and spending controls, aligned editor and import
panels, and added draft status and step counts. Local tests passed (271,
including 26 security cases), as did both builds, lint, license inventory,
dependency audits, Bandit and Semgrep. Local Edge crashed even with an
isolated HTML form. Run the same authenticated Edge check against Compose
on the public Linux CI runner as well. Keep the local Edge option intact.

Step 31 - Draft-only evidence and homepage film

Added a recorded-action prohibition, explicit outcome checks, regex and
missing-field controls, static captions, and a reproducible local video
render. A missing completion declaration cannot establish absence.
Local checks passed with 282 tests, lint, both builds, website checks,
Chrome scenarios, Edge, themes and SQLite backups. The historical audio was subsequently replaced with original synthesis and locally generated Kokoro narration. See ASSET_PROVENANCE.md.

### v0.3.0 review follow-up
Resolve forbidden calls against the recorded snapshot for both new and saved
results. Show all offending step numbers, distinguish verified absence from
incomplete evidence, and prefer an older baseline for the same first agent.
Comparison suggestions use loaded rows only. Agent identity cannot prove
task equivalence, so both selectors remain editable.
Local verification passed with 284 tests, lint, production build, browser
scenarios, Edge, themes and SQLite backup checks.

### v0.3.0 security and comparison checks

Private installation keys are required. See DEPLOY.md and the remediation
section in AUDIT.md for compatibility and retention details. Timeline
evidence follows server-resolved finding indices. Comparisons require two
different IDs and keep their submitted pair when more rows load.

Local verification passed with 290 tests including 32 security tests,
two separate live API tests, browser scenarios, Edge account deletion,
theme and website accessibility checks, backup verification, lint, both
production builds and the license guard. Bandit and five local Semgrep
rules reported zero findings. Docker and remote CI were not run.

### v0.3.0 stable trace and scenario lists

Cursor pages advance strictly below the last returned position. A transactional
SQLite counter prevents reuse after deletion and starts above existing rows.
The SDK and scenario editor follow the cursor. Offset remains available for
the initial page. Refresh for new rows. Updates and unread deletions remain
visible between pages.

Local checks passed with 295 tests, two live API checks, all 14 optional
framework tests, lint, both production builds, website checks, multi-page
editor smoke, authenticated Edge, themes and SQLite backup verification.
