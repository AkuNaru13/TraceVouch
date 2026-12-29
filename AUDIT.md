# TraceVouch security audit

## Local remediation for v0.3.0

This update supersedes the historical statuses below for the local working tree. The original audit is retained for traceability. No hosted environment was assessed.

| Original checks | Local change | Remaining boundary |
| --- | --- | --- |
| 1.1, 1.3 | Removed the built-in key in the service, browser, SDK and containers. CI and smoke use temporary random keys. | Generate a private API_TOKEN before launch. Keep key-only access on a trusted machine. |
| 4.2 | New uploads without IDs receive UUIDs. Demo runs use a full UUID suffix. | Caller-supplied IDs remain supported for import and OTLP interoperability. Never treat IDs as credentials. |
| 5.1 | Bounded trace fields, step count, rule paths, batch imports, search and paging. | Correction to the original finding: the 32-rule cap already existed. New tests check 32 and 33. |
| 6.1, 6.3 | SQLite counters limit login by address and keyed email digest. Reads and writes have workspace and IP counters. Signup requires the private installation key and rejects a filled bot trap. | Basic automated-form screening only. A public service would need separate user provisioning and trusted proxy settings. |
| 6.4 | List APIs cap each response at 100 items. SDK and scenario editor fetch subsequent pages. | SDK callers can set a smaller limit to bound total memory. |
| 9.4, 10.3 | Removed Swagger and its CDN exception. GET /openapi.json requires X-API-KEY. | Local schema access only. |
| 10.5 | Security events store timestamps and event names for failed credentials, denied erasure and deletion. | Check the host's independent access logs. |
| 12.1, 12.3 | Added signup and footer links to the local policy, revision-checked trace deletion and password-confirmed personal account deletion. | Operators must manage exports, shared records, backups and live policy details. No legal certification. |

Report-only items 2.6 and 10.1 remain unchanged. Items 1.2, 1.4, 9.3 and 10.4 still need operator or upstream verification. No credentials were rotated on behalf of the operator.

New endpoints include POST /auth/delete with password and confirmation, and DELETE /traces/{id} with the current revision. Both require the API key and active session. Workload counters are separate from workspace data. The shared database includes security_events. Deletion clears personal rows and sessions while retaining the empty workspace database with write guards.

## Historical baseline

Scope: commit 281de83, local single-user React/Vite web app, FastAPI, bcrypt, PyJWT, SQLite, Python SDK, optional OTLP, Docker Compose and static site. Public repository visibility confirmed. Public multi-user hosting is assessed as a future deployment. No live host was tested.
Skipped: no payments, native mobile, hosted inference, OAuth, recovery, administrator or team roles, cloud storage, marketing tracking, webhook or cookie login paths.

Summary: 22 passed, 14 failed against the public-hosting checklist (0 Critical, 1 High, 9 Medium, 4 Low), 4 cannot verify, 27 not applicable. No fixes applied. 1.1 and 1.3 share a root cause.
Fresh checks: 26 security tests passed. Python runtime and both npm audits clean. Pattern scan covered 774 Git blobs reachable from local refs and frontend/dist. No entropy or full forensic scan. Prior same-commit checks included 284 tests, local smoke with Edge and themes, Bandit and five local Semgrep rules. No new live deployment.

## Route and data inventory

Checked by source review in src/api/main.py. GET unless marked. Each group applies to every listed route. This is not a dynamic test of every endpoint.

- A public (36–214): GET/HEAD /openapi.json, /docs, POST /csp-report, GET/HEAD /health, /healthz.
- B API key plus SQLite throttle (215–222): POST /auth/register, POST /auth/login.
- C API key and verified active user session (223–329): POST /auth/logout, /auth/me, /dashboard, POST /v1/traces, /usage, PUT /usage/budget, /dashboard/traces, /traces/my, /scenarios/my, GET/POST /traces/{id}/visualize.
- D API key and workspace dependency (215,347–671). Without bearer credentials selects shared SQLite. A supplied bearer must verify. POST /traces/validate, GET/POST /traces, /traces/by-id/{id}, /traces/{id}, POST /traces/{id}/assert, /traces/{baseline_id}/compare/{candidate_id}, POST /traces/{id}/replay.
- D continued: GET/POST /scenarios, GET/PUT/DELETE /scenarios/{id}, GET/PUT/DELETE /scenarios/{id}/baseline, /scenarios/{id}/runs, /scenarios/{id}/runs/{run_id}, /scenarios/{id}/revisions, /scenarios/{id}/revisions/{revision}, POST /scenarios/{id}/revisions/{revision}/run, POST /scenarios/validate, POST /scenarios/import, POST /scenarios/run, POST /scenarios/{id}/run.
- T1 shared authentication tables (src/api/auth.py:36–49): users, sessions, attempts.
- T2 workspace traces (src/tracevouch/storage.py:16–94): traces, steps, trace_results, trace_verdicts, otlp_runs, usage_budgets.
- T3 workspace scenarios (same storage module): scenarios, scenario_runs, scenario_baselines, scenario_history.
- Synthetic isolation check with FastAPI TestClient and disposable SQLite: B created scenario (201). A and key-only workspace each got 404 for GET, PUT and DELETE. B still got 200. Backup integrity tests do not establish disaster recovery.

## Findings

Checked identifies the relevant files, routes and tables. Confirmed denotes direct code or test evidence within this scope. Suspected denotes incomplete verification, not a confirmed incident.

### [1.1] Public development key ships — FAIL

Severity: Medium

Evidence / checked: frontend/src/session.ts:1, src/tracevouch/auth.py:7, docker-compose.yml:8 (Confirmed)

Risk: The published fallback grants shared access if left unchanged.

Fix: Require a private runtime key outside explicit demo mode. **Open**

### [1.2] History and ignored files — CAN'T VERIFY

Evidence / checked: .gitignore:5, tests/unit/test_sdk_packaging.py:11 (Suspected)

Risk: 774 reachable Git blobs and local dist scanned for common key patterns. Only the known test fallback matched in history. Deleted remote refs and arbitrary secrets remain unknown.

Fix: Owner reviews secret alerts and previously shared credentials. **Pending verification**

### [1.3] Server key provisioning — FAIL

Severity: High

Evidence / checked: src/tracevouch/auth.py:7, src/api/auth.py:19 (Confirmed)

Risk: JWT defaults to random material but API_TOKEN has a predictable fallback for all installations.

Fix: Fail closed in hosted mode and isolate development credentials. **Open**

### [1.4] Logging — CAN'T VERIFY

Evidence / checked: src/api/main.py:147–202, Dockerfile:23 (Suspected)

Risk: Filtered CSP reports and generic validation errors checked. External access logs and retained exports unverified.

Fix: Owner inspects logging and retention without sharing secrets. **Pending verification**

### [2.1] Server checks — PASS

Evidence / checked: Route inventory A–D, src/api/main.py:215–235 (Confirmed)

Risk: Private routes check active identity. Key-only routes have a separate local workspace.

Fix: Preserve this boundary and require login for any future hosted personal routes. **No change**

### [2.2] Password storage — PASS

Evidence / checked: src/api/auth.py:23,89–126 (Confirmed)

Risk: bcrypt cost 12 with no seeded administrator found.

Fix: Keep password byte limits. **No change**

### [2.3] Password recovery — NOT APPLICABLE

Evidence / checked: A–D (Confirmed)

Risk: No reset or email verification flow.

Fix: Review before adding. **Skipped**

### [2.4] Login throttling — PASS

Evidence / checked: src/api/auth.py:51–73 (Confirmed)

Risk: SQLite counts attempts by client address and action with limits of five signups and ten logins per window.

Fix: Keep boundary tests. **No change**

### [2.5] Signed sessions — PASS

Evidence / checked: src/api/auth.py:76–86,129–176 (Confirmed)

Risk: HS256 only, required claims, one-hour expiry, active session lookup and logout revocation. No login cookies.

Fix: Keep signature and expiry tests. **No change**

### [2.6] Readable tab credentials — FAIL

Severity: Medium

Evidence / checked: frontend/src/pages/Login.tsx:85–86 (Confirmed)

Risk: Injected same-origin JavaScript could read the JWT and API key in sessionStorage.

Fix: Report only per owner instruction. Review session design before hosting. **Open**

### [2.7] OAuth — NOT APPLICABLE

Evidence / checked: A–D (Confirmed)

Risk: No external sign-in provider.

Fix: Review before adding. **Skipped**

### [3.1] Per-user ownership — PASS

Evidence / checked: A–D, T1–T3, src/api/auth.py:158, src/tracevouch/storage.py:20–25 (Confirmed)

Risk: Verified identity selects the database. Synthetic scenario isolation passed. Shared key data has no individual owner by design.

Fix: Keep shared data separate from personal accounts. **No change**

### [3.2] Privilege assignment — PASS

Evidence / checked: src/api/auth.py:26–34,98–108 (Confirmed)

Risk: Only email and password used to register. Server assigns identity.

Fix: Keep role fields out of registration. **No change**

### [3.3] Administration — NOT APPLICABLE

Evidence / checked: A–D (Confirmed)

Risk: No admin API or page found.

Fix: Review before adding. **Skipped**

### [3.4] Entitlements — NOT APPLICABLE

Evidence / checked: A–D (Confirmed)

Risk: No paid tiers enforced or sold.

Fix: Review before charging. **Skipped**

### [3.5] Workspace isolation — PASS

Evidence / checked: T1–T3, tests/integration/test_revisions.py:98 (Confirmed)

Risk: Workspace files are selected by verified identity. No team sharing.

Fix: Keep cross-workspace tests. **No change**

### [3.6] Test routes — PASS

Evidence / checked: A–D, src/api/main.py:36 (Confirmed)

Risk: No debug or credential bypass endpoints identified. Demo recordings are synthetic.

Fix: Keep demos separate from live records. **No change**

### [4.1] SQL parameters — PASS

Evidence / checked: src/tracevouch/storage.py:105–145,318–345, src/tracevouch/editor.py:92, tests/security/test_sql_injection.py (Confirmed)

Risk: Bound query values and tested literal storage. No NoSQL backend.

Fix: Retain regression tests. **No change**

### [4.2] Predictable trace IDs — FAIL

Severity: Low

Evidence / checked: src/tracevouch/models.py:30 (Confirmed)

Risk: Caller-chosen IDs can be predictable within a workspace. IDs do not authorize reads.

Fix: Prefer opaque generated public handles if sharing is added. **Open**

### [4.3] Hosted objects — NOT APPLICABLE

Evidence / checked: src/api/main.py:347–393 (Confirmed)

Risk: No hosted upload bucket or download URLs. Data becomes SQLite rows.

Fix: Protect local files through OS permissions. **Skipped**

### [4.4] Database exposure — PASS

Evidence / checked: src/tracevouch/storage.py:16–26, docker-compose.yml:4–8,26–27 (Confirmed)

Risk: Local SQLite has no database listener. Compose publishes on loopback.

Fix: Keep files outside public roots and encrypt disks. **No change**

### [4.5] Managed DB rules — NOT APPLICABLE

Evidence / checked: T1–T3 (Confirmed)

Risk: No Supabase or Firebase.

Fix: Review if migrated. **Skipped**

### [5.1] Input bounds — FAIL

Severity: Medium

Evidence / checked: src/api/main.py:409–428,581–608, src/tracevouch/models.py:22–31 (Confirmed)

Risk: The request cap and typed models help, but assertion lists lack a count cap and several text fields lack length limits.

Fix: Bound rule count and text lengths and test boundary values. **Open**

### [5.2] Script rendering — PASS

Evidence / checked: frontend/src/pages/TraceViewer.tsx:233, scripts/security-rules.yml:7–16 (Confirmed)

Risk: React text output and offline escaping checks passed for the reviewed paths.

Fix: Keep imported evidence inert. **No change**

### [5.3] Import handling — PASS

Evidence / checked: src/api/main.py:125–146,235–251,347–393 (Confirmed)

Risk: JSON and parsed trace data are validated with a 1 MiB request limit. No uploaded files are served or executed.

Fix: Retain type and size tests. **No change**

### [5.4] URL fetch — NOT APPLICABLE

Evidence / checked: A–D (Confirmed)

Risk: No user-directed server URL fetch found.

Fix: Review if added. **Skipped**

### [5.5] Return URLs — NOT APPLICABLE

Evidence / checked: frontend/src/Workspace.tsx:14 (Confirmed)

Risk: Fixed internal login redirect. No arbitrary return destination found.

Fix: Keep routes internal. **Skipped**

### [5.6] Errors and consistency — PASS

Evidence / checked: src/api/main.py:56–61,147–151,424–432 (Confirmed)

Risk: Generic server errors and revision conflict checks protect the reviewed write paths.

Fix: Continue testing rollback and stale revisions. **No change**

### [6.1] Rate coverage — FAIL

Severity: Medium

Evidence / checked: src/api/main.py:215–223,267–278,383–409, src/api/auth.py:51–73 (Confirmed)

Risk: Auth limits are IP-based. Search, ingestion and evaluation lack comparable user quotas. Live proxy trust is unverified.

Fix: Add per-user and trusted-IP limits before exposing these routes. **Open**

### [6.2] Origins — PASS

Evidence / checked: src/api/main.py:37–39,115–122 (Confirmed)

Risk: Only fixed local origins or absent Origin allowed. No wildcard credentialed CORS found.

Fix: Use exact hosted origins if deployed. **No change**

### [6.3] Automated signup — FAIL

Severity: Low

Evidence / checked: src/api/auth.py:51–73,98 (Confirmed)

Risk: Signups have rate limits but no separate bot challenge. Contact uses mailto.

Fix: For hosted signup add a privacy-preserving challenge or invitations. **Open**

### [6.4] List bounds — FAIL

Severity: Medium

Evidence / checked: src/api/main.py:395–397,468–474 (Confirmed)

Risk: GET /traces returns complete history and GET /scenarios allows unlimited results. Large histories can exhaust memory.

Fix: Add capped pagination with SDK compatibility. **Open**

### [6.5] Cookie CSRF — NOT APPLICABLE

Evidence / checked: frontend/src/session.ts:7, SECURITY.md:46 (Confirmed)

Risk: Explicit bearer headers, no ambient authentication cookies.

Fix: Recheck if cookies are introduced. **Skipped**

### [6.6] Webhook signatures — NOT APPLICABLE

Evidence / checked: A–D (Confirmed)

Risk: No provider webhook. OTLP is authenticated ingestion.

Fix: Recheck before adding webhooks. **Skipped**

### [7.1] Price — NOT APPLICABLE

Evidence / checked: A–D (Confirmed)

Risk: No payments or commercial checkout.

Fix: Review before monetization. **Skipped**

### [7.2] Fulfilment — NOT APPLICABLE

Evidence / checked: A–D (Confirmed)

Risk: No payments or commercial checkout.

Fix: Review before monetization. **Skipped**

### [7.3] Refunds — NOT APPLICABLE

Evidence / checked: A–D (Confirmed)

Risk: No payments or commercial checkout.

Fix: Review before monetization. **Skipped**

### [7.4] Billing keys — NOT APPLICABLE

Evidence / checked: A–D (Confirmed)

Risk: No payments or commercial checkout.

Fix: Review before monetization. **Skipped**

### [7.5] Trials — NOT APPLICABLE

Evidence / checked: A–D (Confirmed)

Risk: No payments or commercial checkout.

Fix: Review before monetization. **Skipped**

### [7.6] Checkout — NOT APPLICABLE

Evidence / checked: A–D (Confirmed)

Risk: No payments or commercial checkout.

Fix: Review before monetization. **Skipped**

### [8.1] Inference costs — NOT APPLICABLE

Evidence / checked: src/sdk/tracevouch_sdk/client.py, A–D (Confirmed)

Risk: App records usage without operating a paid inference service. Budget warnings do not stop external spending.

Fix: Enforce provider limits in the calling application. **Skipped**

### [8.2] Agent authority — NOT APPLICABLE

Evidence / checked: src/api/main.py:450–453 (Confirmed)

Risk: Replay examines recorded evidence. No live AI tool execution service.

Fix: Review if live execution is added. **Skipped**

### [8.3] Recorded output — PASS

Evidence / checked: frontend/src/pages/TraceViewer.tsx:233, scripts/check_scenarios.py (Confirmed)

Risk: Recorded model output rendered as data. Offline escaping check passed.

Fix: Keep output inert. **No change**

### [8.4] System prompts — NOT APPLICABLE

Evidence / checked: A–D (Confirmed)

Risk: No hosted prompt pipeline.

Fix: Review when introduced. **Skipped**

### [8.5] Recorded history — PASS

Evidence / checked: T1–T3, src/tracevouch/storage.py:20–25 (Confirmed)

Risk: History and search follow the selected workspace. No vector service.

Fix: Keep per-user separation. **No change**

### [9.1] Dependency advisories — PASS

Evidence / checked: requirements.txt, frontend/package-lock.json, video/intro/package-lock.json (Confirmed)

Risk: Fresh pip-audit and both npm audits found zero known vulnerabilities in scope. Optional tool environments excluded.

Fix: Rescan after dependency changes. **No change**

### [9.2] Dependency reproducibility — PASS

Evidence / checked: requirements.txt:1, frontend/package-lock.json, video/intro/package-lock.json (Confirmed)

Risk: Runtime Python pins and both npm locks tracked. SDK library version ranges serve consumers.

Fix: Retain locks and review updates. **No change**

### [9.3] Repository and package instructions — CAN'T VERIFY

Evidence / checked: AGENTS.md, CLAUDE.md, package manifests, frontend/package-lock.json:2478, video/intro/package-lock.json:1295 (Suspected)

Risk: No suspicious root hooks in reviewed manifests. fsevents and esbuild declare install scripts. Full upstream execution and every documentation revision not verified.

Fix: Review lifecycle sources in a clean builder before trusting a new lock. **Pending verification**

### [9.4] Swagger script origin — FAIL

Severity: Medium

Evidence / checked: src/api/main.py:64–74 (Confirmed)

Risk: Rendered docs request Swagger UI from jsDelivr using floating major version 5. Third-party JS runs on the API origin.

Fix: Self-host a vetted pinned version or disable hosted docs. **Open**

### [10.1] Response headers — FAIL

Severity: Low

Evidence / checked: src/api/main.py:41–53, frontend/vite.config.ts:7–21 (Confirmed)

Risk: CSP including frame protection, nosniff and referrer controls present. Permissions-Policy absent from both configurations.

Fix: Report only. Define a minimal policy at deployment. **Open**

### [10.2] Debug settings — PASS

Evidence / checked: src/api/main.py:36, frontend/vite.config.ts, Dockerfile:23 (Confirmed)

Risk: No debug flag or explicit production source map enablement found. Vite dev is for local use.

Fix: Verify deployed artifacts separately. **No change**

### [10.3] API documentation — FAIL

Severity: Low

Evidence / checked: src/api/main.py:36,64, inventory A (Confirmed)

Risk: Docs and OpenAPI schema accessible without login. ReDoc disabled.

Fix: Restrict docs outside local development. **Open**

### [10.4] Live file exposure — CAN'T VERIFY

Evidence / checked: .gitignore:1–24, Dockerfile:16–23, frontend/vite.config.ts (Suspected)

Risk: No tracked database or private key files found. Live server roots, listing and backup access not verified.

Fix: Owner checks actual hosting rules and release contents. **Pending verification**

### [10.5] Authentication records — FAIL

Severity: Medium

Evidence / checked: src/api/auth.py:51–73,112–127, SECURITY.md:42 (Confirmed)

Risk: Counters and CSP logging do not provide a durable failed-login history.

Fix: Record minimal outcome, timestamp and opaque event ID with retention limits. **Open**

### [11.1] Polling — PASS

Evidence / checked: frontend/src/pages/Dashboard.tsx, frontend/src/Toast.tsx (Confirmed)

Risk: Reviewed timers are bounded. No repeating setInterval found in frontend/src.

Fix: Retain cleanup. **No change**

### [11.2] Recurring work — PASS

Evidence / checked: A–D, frontend/src, src/sdk/tracevouch_sdk/client.py (Confirmed)

Risk: No self-scheduling paid inference or unlimited paid retry flow identified.

Fix: Review future automation. **No change**

### [11.3] Duplicate files — PASS

Evidence / checked: Git tracked nonempty file content hashes (Confirmed)

Risk: Only identical pairs were root and SDK LICENSE plus LICENSES/OFL-1.1.txt and frontend/public/fonts/OFL.txt. Both copies serve distribution. No dead-code removal proposed.

Fix: Keep both. Hash comparison does not prove absence of dead code. **No change**

### [12.1] Privacy and terms — FAIL

Severity: Medium

Evidence / checked: frontend/src/pages/Login.tsx, frontend/src/pages/Website.tsx, README.md:539 (Confirmed)

Risk: No linked signup and footer privacy and service terms found. MIT covers software licensing.

Fix: Publish accurate data, purpose, storage, sharing, retention and contact information before public accounts. **Open**

### [12.2] Tracking consent — NOT APPLICABLE

Evidence / checked: frontend/index.html, frontend/src/pages/Website.tsx (Confirmed)

Risk: No marketing analytics, pixels or session replay identified in the reviewed application.

Fix: Recheck when adding tracking. **Skipped**

### [12.3] Deletion lifecycle — FAIL

Severity: Medium

Evidence / checked: src/tracevouch/editor.py:92, src/tracevouch/storage.py:29–43, A–D (Confirmed)

Risk: Scenario deletion cascades to related tables. No complete account and trace erasure flow or backup expiry procedure found.

Fix: Document and test deletion across shared records, per-user files, exports and backup retention. **Open**

### [13.1] Credential storage — NOT APPLICABLE

Evidence / checked: Tracked project manifests (Confirmed)

Risk: No native mobile client.

Fix: Review if a native app is introduced. **Skipped**

### [13.2] Transport — NOT APPLICABLE

Evidence / checked: Tracked project manifests (Confirmed)

Risk: No native mobile client.

Fix: Review if a native app is introduced. **Skipped**

### [13.3] Deep links — NOT APPLICABLE

Evidence / checked: Tracked project manifests (Confirmed)

Risk: No native mobile client.

Fix: Review if a native app is introduced. **Skipped**

### [13.4] WebView — NOT APPLICABLE

Evidence / checked: Tracked project manifests (Confirmed)

Risk: No native mobile client.

Fix: Review if a native app is introduced. **Skipped**

### [13.5] Permissions — NOT APPLICABLE

Evidence / checked: Tracked project manifests (Confirmed)

Risk: No native mobile client.

Fix: Review if a native app is introduced. **Skipped**

### [13.6] Account deletion — NOT APPLICABLE

Evidence / checked: Tracked project manifests (Confirmed)

Risk: No native mobile client.

Fix: Review if a native app is introduced. **Skipped**

### [13.7] Mobile release — NOT APPLICABLE

Evidence / checked: Tracked project manifests (Confirmed)

Risk: No native mobile client.

Fix: Review if a native app is introduced. **Skipped**

## Owner follow-up and live checks

- H1–H4 Confirm any credentials shared in chats, tickets or public history have been rotated. Check GitHub secret alerts and two-factor authentication on GitHub, hosting and email. Confirm caps or alerts on any external paid services.
- H5–H7 Repeat isolation on staging for each data type using two synthetic users. Confirm only the owner can read and change records. Inventory old exports and backups. Restore one backup to an isolated directory, run SQLite integrity_check and compare sample records before accepting it.
- H11, H13, H14 Confirm no test records in live storage, rehearse restoring the prior build and compatible data, and verify downtime and error notifications.
- Live only: inspect hosting document roots, disable directory indexes and exclude dotfiles, keys, databases and backups. Inspect response headers for the site and API. Verify a private runtime key, HTTPS, restricted docs, proxy client identity, log redaction and retention. Repeat tests only in authorized environments.
- If a key leaks: identify the affected credential and every project using it, revoke it, replace it everywhere, redeploy affected services, then inspect usage and bills.
- Security contact: SECURITY.md:75 directs private reports to the maintainer AkuNaru13. Confirm a working private channel before launch. Do not post sensitive details in public issues.
- Repeat before major releases, after adding payments, uploads or AI, and every three months.

This catches the most common and most damaging mistakes. It is not a professional penetration test. Before handling payments or sensitive data at scale, get a human security review.
