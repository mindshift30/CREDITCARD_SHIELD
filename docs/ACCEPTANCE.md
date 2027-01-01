# Phase 10 verification record

Done means demonstrated for the local fictional workflow named in the row. Partial identifies narrower coverage or an unmet target. Missing means no implementation or no direct evidence. Tests below are under backend/tests with the test_ prefix omitted. The [runtime catalogue](API.md) lists concrete route spellings, including alias routes. Parameter names such as key and case_id denote UUIDs.

## PRD §14 endpoint and feature matrix

| Operations under /api/v1 | Status | Evidence and boundary |
|---|---|---|
| GET members, POST invitations, PATCH members/{id} | Done | register_invite_role_changes_and_audit and two invitation acceptances during rehearsal |
| GET dashboard, transactions, transactions/{id} | Done | dashboard_metric_filters_and_drilldown, cards_and_history and cold runs |
| POST transactions/simulate and transactions/ingest | Done | Cold runs with actual synthetic model, API key, duplicate and quota |
| POST transactions/import | Partial | CSV preview, validation, ownership and duplicates tested. Bounded import runs synchronously without a queued import worker |
| GET predictions/{id}/explanation | Done | model_api_loopback_and_outage, stored 87 fixture score and Bank B denial |
| GET and POST rules, PATCH rules/{id} | Done | rule_versions_preview_scope_and_audit |
| GET and POST cases, PATCH cases/{id}, POST cases/{id}/notes | Done | manual_low_risk_and_filters, lifecycle_assignment_evidence_and_human_label and both rehearsals |
| GET alerts, PATCH alerts/{id} | Done | high_risk_duplicate_and_alert_audit and model_api_loopback_and_outage verify both routes |
| GET customers/{id}/behaviour | Done | customer_aliases_and_tenant_behaviour verifies own workspace, customer and foreign denial. Limited to 100 rows |
| GET me/transactions, POST me/disputes | Done | customer_aliases_and_tenant_behaviour, two_customers_one_bank and dispute_status_and_privacy |
| GET models, POST training-runs, POST models/{id}/activate | Partial | candidate_requires_confirmation, model_calibration_shap_anomaly_and_rollback. Local synthetic logistic training is synchronous. No remote training service |
| POST ai/chat, cases/{id}/summary and knowledge/documents | Done | Phase 9 knowledge scope, injection, stale content, draft recovery and human acceptance tests. Local extraction and templates only |
| POST reports, GET reports/{id} | Done | reports_and_preferences, administration_and_revoked_reports, csv_formula_protection and rehearsal download |
| GET usage, PATCH subscription | Done | roles_limits_and_invoices and Enterprise Demo switch in both runs |
| POST api-keys, DELETE api-keys/{id} | Done | key_lifecycle and cold rehearsals |
| GET and POST webhooks | Done | sandbox_signature_retry_history_and_isolation. In-process sandbox with manual dispatch only |
| GET audit-logs and platform/organisations | Done | tenant_roles_and_target_isolation, roles_limits_and_invoices and platform aggregate check |
| WS ws/transactions | Done | Actual ticketed socket received unusual event in both cold runs. Resume and revocation tested on shared live handler |

## PRD §17 acceptance

| Scenario | Status | Observed evidence |
|---|---|---|
| Foreign transaction ID | Done | Bank B denied Bank A transaction in both runs |
| Analyst plan or role update | Done | roles_limits_and_invoices and tenant_roles_and_target_isolation reject unauthorised mutations |
| Another customer's ID | Done | two_customers_one_bank exercises direct same-bank access |
| Identical event twice | Done | Cold runs returned duplicate with total usage three for two simulations and one unique ingestion. concurrent_ingestion_and_last_quota_slot covers races |
| Invalid input or unavailable model | Done | Negative amount rejected with 422. Loopback scorer stopped, explicit unavailable status and simulated review |
| High risk | Done | external_high_risk_and_failure verifies critical score and case. Rehearsals used an explicit hold rule alongside model inference |
| Analyst closes case | Done | lifecycle_assignment_evidence_and_human_label checks actor, time, reason and disposition |
| Chronological model | Done | Generated 16,000 fictional rows, 9,600 train, 3,200 validation, 3,200 test for baselines. See [metrics and limitations](DEMO.md) |
| Foreign knowledge request | Done | Tenant-scoped retrieval and abstention with injection tests. No hosted LLM tested |
| Revoked key or quota | Done | Both cold runs denied further ingestion and usage stayed fixed |
| WebSocket disconnect | Partial | websocket_resume_order_and_tenant_scope and Phase5 React merge/reconnect tests. No destructive network interruption during a live browser transaction |
| Foreign report | Done | Both cold rehearsals denied direct download to Bank B |
| Private webhook | Done | sandbox_signature_retry_history_and_isolation and endpoint allowlist. No external delivery |

## Rehearsal protocol

A clean-source equivalent copied Git-listed and prospective files into an ignored directory without existing environment, datasets, dependencies or builds. Installed Python 3.11 requirements, trained synthetic models, and completed offline npm ci using locally cached archives after restoring missing lockfile resolution and integrity metadata. The two earlier npm attempts failed with ETARGET on ws 7.5.16. Production compilation succeeded. An isolated loopback PostgreSQL 17 cluster used port 55439. Two empty databases each reached Alembic 0008, passed alembic check, ran seed and enabled all seven users via the same provisioning function with an ephemeral password callback. Interactive masked dialogs were not automated.

Cold runs used PowerShell scripts, HTTP and an actual WebSocket. Timing is automated elapsed seconds, excluding narration and browser clicks. Each run registered new A and B workspaces, upgraded A, accepted an analyst invite, compared models, approved and activated logistic regression, created an amount rule and sandbox webhook, simulated INR 100 and 9,000, checked live delivery, dashboard count and stored explanation, opened the resulting investigation, requested a draft, submitted an edited review through the approval endpoint, closed with reason, changed thresholds, checked activation history, exported CSV and denied B. The final steps issued a key, posted twice, checked platform access and metering, exhausted the limit and revoked the key. These automated approval calls exercise the workflow only. A human should review the evidence during the presentation.

| Database | Cold readiness | Workflow | Workflow including extra stop, start and dispatch |
|---|---:|---:|---:|
| rehearsal1 | 15.130 s | 13.511 s | 30.984 s |
| rehearsal2 | 13.972 s | 10.977 s | 27.986 s |

Both restarts retained the reviewed job, denied access from B and delivered pending sandbox events. A separate browser worker test covers queued jobs before startup. A custom-format pg_dump of the first synthetic database restored to an empty third database with all 39 table counts matching and 650 total rows. Counts do not prove byte-level identity. No user database was restored. The first untimed attempt exposed a PowerShell automatic variable collision, now corrected. An unprefixed event key then returned 422 and the fixture was corrected to use sim-.

## Performance and model integration

**Partial. The ten-client target was met after one concurrent warm-up wave in both follow-up runs. The five-wave benchmark that includes the first burst still missed it.** Windows laptop, Intel Core i5-5200U at 2.20 GHz, local PostgreSQL 17 and FastAPI on loopback. Ten independent persistent httpx clients used one fictional Enterprise Demo workspace, one ingest key, one card and distinct sim-prefixed events. The approved synthetic logistic model, explanation, anomaly and transaction persistence paths were enabled. Ten threads waited at a barrier before each wave. A monotonic timer covered POST /api/v1/transactions/ingest through receipt of the full response, excluding fixture creation and client setup. Each result had to succeed, be unique and be scored. Nearest-rank p95 is the 48th sorted time of 50, or 95th of 100. These are HTTP measurements, separate from classifier-only timings.

| Workload | First request ms | Median ms | p95 ms | Maximum ms |
|---|---:|---:|---:|---:|
| Original, 5 waves after one request | 2699.25 | 1049.00 | 1980.54 | 2080.56 |
| Optimized, same workload on second database | 1688.56 | 723.43 | 1378.26 | 1488.06 |
| Optimized, 10 measured waves after one request and one full warm wave | 4816.06 | 817.42 | 1580.06 | 1817.71 |

The first extended run hit the 120/minute IP throttle after earlier traffic and was discarded. The complete repeat used a fresh service window and retained the original throttle. Its warm wave maximum was 2262.49 ms. Timings vary with local load and data history. Same-bank writes serialize through a workspace lock to preserve quota and duplicate guarantees. Future work should profile shorter critical sections and concurrent persistence before making service-level promises.

Single-event preprocessing uses fitted scaler statistics and one-hot categories. Isolation Forest uses fitted leaf depths from the pinned scikit-learn implementation. After dependency changes rerun test_single_row_matches_fitted_pipelines. It compared 82 synthetic rows including an unseen location to the full pipelines at 1e-12 relative and absolute tolerance. These are equivalence checks, not new model metrics.

The MODEL_API_URL test used a loopback HTTP fixture, including OpenAPI discovery, categories and the exact score request. The fixture supplied a fixed 87 solely to verify the integration. After shutdown the requested external score became unavailable and required review. No hosted service or real data was used. Local scoring with MODEL_API_URL blank worked during both rehearsals.

### Follow-up profiling and comparable repeats

Ten simultaneous HTTP clients, one bank, one card and key, identical synthetic request generator, five or ten synchronized waves and the same nearest-rank statistic as above. The isolated PostgreSQL cluster remained running between repeats. Each repeat started a new application process using the same fictional workspace with accumulating transaction history, no synthetic delay or mock scorer. Every request returned a unique scored transaction. One untimed integration attempt failed with a stale merchant variable during the query rewrite. That reference was fixed before measuring. The timing probes were removed from the disposable copy before the four final runs.

| Run | First single ms | Full warm-up wave max ms | Measured N | Minimum ms | Median ms | p95 ms | Maximum ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| A, first burst included | 1726.33 | None | 50 | 116.34 | 462.90 | 1186.79 | 1469.88 |
| B, first burst included | 2421.37 | None | 50 | 95.28 | 438.95 | 1285.91 | 1570.12 |
| C, steady state | 2139.48 | 1389.90 | 100 | 88.08 | 332.25 | 554.57 | 844.76 |
| D, steady state | 1732.25 | 1360.23 | 100 | 85.27 | 346.62 | 598.48 | 829.53 |

Temporary per-thread timers and SQLAlchemy execution hooks measured the ingestion service between entry and return. They exclude initial key lookup, HTTP parsing, response and commit. The baseline recorded 32 statements per event, median organisation-lock call 414.58 ms, median local scoring 2.22 ms and mean time in ingestion after lock acquisition 147.12 ms. Reducing SQL work dropped the count to 18. A second probe found a median 26.75 ms catalogue query. PostgreSQL EXPLAIN ANALYZE on the equivalent read showed 30.13 ms first planning time and 0.48 ms on reuse. Retaining ten connections instead of five, while keeping a total ceiling of fifteen, cut median catalogue time to 2.07 ms in the next probe. Mean ingestion time after the lock was 82.29 ms and mean commit time 1.57 ms. That probe still showed 160.71 ms after lock acquisition per first-wave event versus 48.50 ms in the fifth wave. Instrumented end-to-end p95 was 1551.60 ms before the follow-up and 1368.48 ms after it. Timings vary, so use the uninstrumented repeats for acceptance.

The changes retain current key and membership checks, tenant ownership, duplicate handling, quota locking, same-card history, synchronous scoring, isolation anomaly scoring, explanations, rule evaluation and atomic outbox, case, alert and audit writes. A higher idle connection allowance costs database resources. First use still incurs model loading and connection and query preparation. Same-card requests also queue behind earlier writes. No prefilled pool or precomputed responses were used. Further changes to ordering or locking would require a separate concurrency design and recovery review.

## Verification commands

From backend with the configured local test database, run the following in PowerShell. Browser tests use a production build, Edge, free ports 3000 and 8000 and a local Playwright installation. Tests create disposable schemas. Keep any application server stopped during browser tests.

```powershell
.\.venv\Scripts\python.exe -m pytest -q --tb=short
# If needed install the optional runner in the virtual environment
.\.venv\Scripts\python.exe -m pip install playwright
.\.venv\Scripts\python.exe -m pytest tests/browser_phase10.py tests/browser_phase7.py tests/browser_phase8.py tests/browser_phase9.py -q -s --tb=short
```

From frontend run the following.

```powershell
$env:CI='true'
npm.cmd test -- --watchAll=false --runInBand --silent
npm.cmd run build
```

## Requirements, operations and release boundaries

| PRD scope | Status | Evidence |
|---|---|---|
| Core identity, workspaces and tenant isolation | Done | test_phase2_auth, same-bank ownership regression, cross-bank API denials and five signed-in browser contexts |
| Core simulation, scoring, dashboard, alerts, investigation and audit | Done | Local model activation, WebSocket delivery, confirmed database writes, audit tests and the two cold rehearsals |
| Advanced models, rules, explainability and behaviour | Done | Synthetic model regeneration, Phase 6 calibration, explanation, rule and rollback tests. No real-world performance inference |
| Portal, protected reports and administration | Done | Signed-in cards, dispute, customer search, settings, audit, CSV and PDF tests. Bank B direct denial |
| Sandbox and subscription controls | Done | Scoped ingestion and revocation, monthly usage, concurrent last slot, signed retry tests and post-restart manual dispatch |
| Optional intelligence | Done | Separate autoencoder, bounded graph, drift, geographic and tenant knowledge tests. Queued report before worker startup reached ready. No generative provider |
| Reliability | Partial | Fresh migration, seed, schema check, graceful restart, duplicate handling and count-based restore verified. No forced machine crash or point-in-time recovery |
| Usability and accessibility | Partial | Signed-in navigation at desktop and 390px, skip link and keyboard checks, form validation, expired session and offline retry. No screen-reader audit or exhaustive browser/device matrix |
| Performance | Partial | Both full warm-up repeats passed. Both first-burst repeats missed. Dashboard RTL tests pass at normal timeout |
| Hosted deployment, production delivery and live payment gateways | Missing | Deliberately outside this fictional local demo. No hosted HTTPS, real payment, production mail or live webhook claim |
| Submission materials | Done | README, runtime API reference, logical diagrams, synthetic screenshots, presentation and viva prompts. Git publication and submission are separate decisions |

The working-tree and history review used git ls-files with cached and non-ignored prospective paths plus git rev-list --objects --all and git cat-file. It inspected 183 current paths and 146 historical blobs across seven local commits for credential patterns, database URLs, long card-like strings, raw datasets and generated artifacts. Matches were example configuration, masked prompt code and decimal digits in evaluation JSON. No suspected live credential, raw dataset or trained binary was identified. This is a heuristic review of local refs, not a guarantee about all possible encodings, remote refs, ignored local files or unreachable history. Keep .phase10, .env, mail, PostgreSQL clusters, model files, build and runtime output private.

## Initial release verification

- Backend — 60 passed in 213.36 seconds with two Starlette/AnyIO and cookie deprecations. The earlier 58-test run also passed before adding direct aliases and pipeline equivalence coverage.
- React — 40 passed in nine suites in 58.351 seconds at default test timeouts. The corrected CSV separator assertion followed a 39/40 intermediate result. The final production build compiled successfully.
- Headless Edge against the production bundle — five passed in 120.08 seconds with six dependency deprecations. Visited the sidebar links for platform admin, Bank A administrator, analyst, customer and Bank B administrator at 1366 and 390 pixels wide. The initial 408-pixel dashboard overflow at 390 pixels was corrected. Final navigation recorded zero unexpected HTTP/page errors and zero document overflows. Expected browser diagnostics included unauthenticated or expired refresh 401s, a deliberate cross-bank 404 and a refused connection while the test API was stopped.
- Browser actions included keyboard registration, reset request intercepted in memory, reload, session expiry, logout, offline retry, invalid and valid simulation, CSV download, preview, import and duplicate detection, card controls and disputes, profile search, audit and settings, CSV/PDF downloads, developer keys, sandbox retry, plan and quota controls, analytics, approved policy retrieval, pre-start job recovery, draft acceptance and Bank B abstention. The separate cold workflow exercised additional operations through HTTP and WebSocket rather than mouse clicks. Human approval in automation means the test acted as a reviewer. No claim of exhaustive control, loading-state, keyboard or error-path coverage.
- The offline HTML presentation loaded both images and all six slides fit 1366 by 768 in Edge with keyboard navigation. Four sanitized screenshots were visually inspected. The API PowerShell example was syntax checked. Equivalent ingest requests were exercised through the Python HTTP driver. The clean dependency build used local caches. The final frontend edits were rebuilt and exercised in the working checkout. The two timed API rehearsals preceded final UI wording and responsive changes.

## Latest regression after the performance follow-up

- Backend pytest passed 61 tests in 137.57 seconds with two deprecation warnings. The new test_scoring_catalogue_isolation_and_atomic_side_effects rejects each foreign card, merchant and device, verifies zero usage and no transaction, case, alert or outbox row, and rejects foreign webhook targets. Existing rollback, concurrent last-slot, duplicate, signed delivery, model equivalence, SHAP and anomaly tests also passed.
- React passed 40 tests in nine suites at default timeout in 48.982 seconds. No React application source or dependency changes were made in this follow-up. The existing production build was exercised in Edge with the updated backend. All five browser tests passed in 114.66 seconds with six dependency warnings, no unexpected navigation errors or overflow. The cross-bank direct request returned the expected 404.
- Verified all six updated presentation slides in Edge at 1366 by 768. The isolated rehearsal PostgreSQL cluster was stopped after the tests. Backend, frontend and browser commands are listed above. The first concurrent burst remains above target and the results are local measurements only.
