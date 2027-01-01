# Progress
## Phase 0 - Foundation COMPLETE
- CRA/FastAPI foundation, health and PostgreSQL 17.12 project-local binaries/cluster verified; env templates, Alembic and README setup. No system service; backend 4/frontend 3 tests and build passed, live DB connected, external score scale 0-100.
## Phase 1 - Database COMPLETE
- 34 SQLAlchemy tables, Alembic 0001, composite tenant FK/unique constraints, platform administrator separate from memberships; seed Bank A/B, seven users, four customers/cards; external candidate per tenant.
- Backend 12 tests passed; migration round-trip, seed idempotency, database constraints and no drift verified.
## Phase 2 - Identity and tenancy COMPLETE
- Argon2id, JWT/rotating revocable refresh sessions, profile/reset/invitations, team/workspaces, scoped role routes, audit logs and public pages; platform aggregate-only.
- Alembic 0002: 37 tables, no drift. Backend 18 tests, frontend 9 tests and production build passed. Local seed-password provisioning (terminal or --gui), no hard-coded passwords.
## Phase 3 - Transactions and baseline ML COMPLETE
- Alembic 0003 applied, no drift; PostgreSQL running. Tenant-scoped simulator, CSV preview/import, authenticated API-key ingestion, transaction filters/export/details, shared features, risk scoring and model registry implemented.
- Synthetic: 16,000 generated rows; anonymised raw creditcard.csv: 284,807 rows, separate experiment. Chronological 60/20/20 splits (ties kept together), train-only preprocessing, validation F1 threshold. Aggregate measured metrics, confusion matrices, class balance and latency in machine_learning/evaluation/*_metrics.json.
- Synthetic test F1: LR 0.5221, RF 0.4949; anonymised LR 0.7752, RF 0.7943. Local SHA256-versioned candidates registered for both seeded banks; organisation admin approval/activation required. Scores uncalibrated; demo cutoffs are not production policy.
- MODEL_API_URL: exact nine-field schema and 14 categories verified; fictional live score 2/100, 3.478s including contract check. Intermittent timeout observed; bounded timeout, strict response checks, review on failure, no automatic approval; external metrics unknown.
- Backend 24 tests passed (2 deprecation warnings); frontend 12 tests passed (Router future warnings), production build passed. Tests include tenant/customer scope, ingestion/idempotency, CSV, review and local model activation/scoring.
- Raw/generated data, artifacts, secrets and local mail remain ignored. Production HTTPS/cookie/mail/auth hardening pending.
## Phase 4 - Fraud investigations COMPLETE
- Alembic 0004 applied; no drift. Fraud detection, alert acknowledgement, case queue/detail, reviewer assignment, notes, timeline, disposition/reopening and transaction links implemented. One case per tenant/transaction; row lock + database UNIQUE.
- Human closure needs disposition/reason; admin-only reopening; actor/time/reason audited in UTC. Duplicate-safe cases and acknowledgement. Health 200; anonymous 401.
- 100-case local latency median/p95 ms: fraud 98.33/971.69, queue 42.74/60.01, alerts 34.11/114.47, detail 42.74/74.40 (15 requests each, mock scoring; not production SLA).
- Final regression: backend 29 passed (2 dependency warnings), frontend 16 passed (4 suites), production build passed. Five new PostgreSQL API tests and four RTL tests cover isolation, invalid transitions, audit/closure, duplicate and acknowledgement idempotency; no signed-in manual browser test. Existing live data untouched.
## Phase 5 - Dashboard and live monitor COMPLETE
- Dashboard filters/drill-down, risk comparison and scores, merchant/device summaries and unusual patterns implemented; simulated flagged/verified counts distinct, currency totals separate.
- Migration 0005 applied, no drift. Durable tenant sequence, scoped live ticket/Origin checks, reconnect replay with dedupe and pause; existing records preserved.
- Final regression: backend 33 passed (2 dependency warnings), frontend 20 passed, production build passed. Tenant/role checks, drilldown, backdated replay, revocation, pause/reconnect and dedup tested. Actual Uvicorn WebSocket upgrade/invalid-ticket rejection passed; no signed-in manual browser check.
## Phase 6 - Advanced ML and rules COMPLETE
- XGBoost validation-calibrated, Isolation Forest separate anomaly score, grouped SHAP, historical behaviour snapshots; versioned rules/preview, comparison and rollback implemented.
- Synthetic XGB test precision 0.4568, recall 0.5068, F1 0.4805, PR-AUC 0.5130, ROC-AUC 0.8358, classifier-only p95 14.58ms; validation Brier 0.1138 -> 0.0342, demo hold/urgent thresholds had zero validation recall. Isolation Forest test PR-AUC 0.4012, 155/3200 unusual. Metrics in advanced_metrics.json; no auto-activation, both banks candidate.
- Backend 36 passed (2 dependency warnings), frontend 24 passed, production build passed; actual SHAP smoke on 3 models, first cold import ~7.9s. Alembic 0005 head/no drift, no new schema. No signed-in manual browser check. Run advanced training per README, restart backend/frontend; Phase 7 not started.
## Phase 7 - Customer portal, administration and reports COMPLETE
- Personal spending, cards, recent alerts, scoped transaction details and disputes with simulated case updates. Staff customer search, admin risk/alert/report settings, searchable audit and creator-only CSV/PDF downloads.
- PostgreSQL running. Backend venv: python -m pip install -r requirements.txt, alembic upgrade head, alembic check. Revision 0006 applied, no drift. Start the app per README.
- Backend: python -m pytest -q --tb=short (43 passed, 2 dependency warnings). Includes two customers in one bank, tenant and role boundaries, raw field lists, freeze enforcement for simulation/import, audit, revoked access, CSV safety and PUT preflight.
- Frontend: npm test -- --watchAll=false --runInBand --silent --testTimeout=30000 (29 passed, 7 suites). Initial Phase 5 dashboard test exceeded default 5s. npm run build passed.
- Opt-in from backend after build with free ports 3000/8000 and Edge: $env:PYTHONPATH="$PWD/.venv/browser-test"; .venv/Scripts/python.exe -m pytest tests/browser_phase7.py -q (Playwright installed in .venv/browser-test). 1 passed, 3 dependency warnings. Signed-in Bank A customer/analyst/admin and Bank B customer via localhost:3000 against isolated PostgreSQL. CSV transaction and PDF signature verified. Separately rendered 33 fictional transactions via reports.render and inspected both pages with Poppler. Five expected columns, 32+1 rows, repeated headers, totals and page numbers legible, no clipping or unexpected private fields.
- No Phase 8 work started.
## Phase 8 - SaaS and sandbox integration COMPLETE
- Backend-enforced plans, UTC usage, simulated invoices, scoped expiring ingestion keys, atomic outbox, signed mock deliveries, retries, developer portal and aggregate platform controls. Both local seeded banks verified on Enterprise Demo.
- PostgreSQL running. Backend venv: alembic upgrade head, alembic current (0007), alembic check (no drift). First migration attempt rolled back on JSON bind parsing, corrected and reapplied.
- Backend: python -m pytest -q --tb=short (50 passed, 2 dependency warnings). Two-connection duplicate race produced one insert and one replay. Last slot produced one insert and one 429. Verified rollback, expiry/revocation, isolation, member and workspace limits, API counts, month rollover, entitlement gates, signed retries, timeout exhaustion, cancellation and private endpoint rejection.
- Frontend: npm test -- --watchAll=false --runInBand --silent --testTimeout=30000 (34 passed, 8 suites). npm run build passed.
- From backend with ports 3000/8000 free: $env:PYTHONPATH="$PWD/.venv/browser-test"; .venv/Scripts/python.exe -m pytest tests/browser_phase8.py -s -q --tb=short (1 passed, 3 dependency warnings). First harness shared a savepoint across concurrent requests and failed. Disposable schema with independent connections passed twice, including final build. Edge checked admin key creation, duplicate ingestion, retry, revoke, monthly usage, plan change, analyst denial, platform health and custom quota persistence.
- Local simulation only. Run due deliveries in the portal or start python -m app.workers.webhooks per README. Dispatch tested through portal and API, continuous polling not soak-tested. No real payments or external webhook requests. Phase 9 untouched.
## Phase 9 - Local intelligence and review workflows COMPLETE
- Migration 0008 applied, alembic current and alembic check passed. PostgreSQL running. Preserved prior work. Network, drift, fictional geography, optional autoencoder, six local workflows, approved policy retrieval and durable human-reviewed drafts implemented.
- From root: backend/.venv/Scripts/python.exe -m machine_learning.training.autoencoder. Legitimate-only fit 9,187 rows. Validation legitimate p95 MSE threshold 0.171890. Synthetic held-out n=3,200 (146 fraud), TN 2,900 / FP 154 / FN 99 / TP 47. Precision 0.2338, recall 0.3219, F1 0.2709, PR-AUC 0.2372, ROC-AUC 0.7732, p95 single-row 10.64 ms. See machine_learning/evaluation/autoencoder_metrics.json. Artifact ignored, separate approval required.
- Backend venv: python -m pytest -q --tb=short (56 passed, 2 dependency warnings). Tested tenant and role boundaries, approval gates, stale chunks and drafts, injection, abstention, training isolation, unknown geography, drift and graph counts, rollback recovery and one-time note acceptance.
- Frontend: npm test -- --watchAll=false --runInBand --silent --testTimeout=30000 (40 passed, 9 suites), npm run build passed.
- From backend with ports 3000/8000 free: $env:PYTHONPATH="$PWD/.venv/browser-test"; .venv/Scripts/python.exe -m pytest tests/browser_phase9.py -s -q --tb=short. Edge test passed twice (3 dependency warnings). Final run verified pre-start queued report recovery, admin/analyst policy and model controls, drafting, edited note approval, Bank B abstention and customer denial. Separate -k two_workers passed (1 warning), one claim and one completion audit.
- Limits: extractive English term matching, local templates, small samples explicitly marked, no Gemini, TensorFlow or external tiles. Rollback and pre-start recovery verified without force-killing the desktop. No Phase 10 work.

## Phase 10 - Local QA checkpoint for review

- Preserved Phases 1-9. Added PRD routes, local candidate training, guarded PowerShell controls, local-first simulation, mobile layout, keyboard skip link, offline retry and scoring optimizations. No commit, push or submission.
- See [acceptance matrix, timings, commands and limits](ACCEPTANCE.md), [API](API.md), [architecture](ARCHITECTURE.md), [presentation](presentation.html), [viva](DEMO.md) and [screenshots](screenshots/).
- Clean Python requirements and synthetic regeneration passed. Fixed incomplete npm resolution metadata after ws ETARGET. Offline clean install and build succeeded. Two empty PostgreSQL databases reached 0008 with no drift and seven enabled users each. Restore matched 39 tables and 650 rows.
- Backend pytest 60 passed (2 warnings). React 40 passed in 9 suites at normal timeout. Production build passed. Edge 5 passed (6 warnings), including signed-in navigation, offline recovery, mobile widths, role and Bank B checks. Earlier CSV assertion and dashboard overflow resolved.
- Cold readiness 15.130 / 13.972 seconds. Automated demo actions 13.511 / 10.977 seconds. Sandbox dispatch and job access after restart passed. Queued worker recovery covered separately. Synthetic rehearsal cluster stopped.
- Performance target missed. Ten-client HTTP p95 improved from 1980.54 to 1378.26 ms over 50 requests. A separate 100-request run measured 1580.06 ms. No hosted provider tested. Imports and candidate fitting remain synchronous. Browser checks sample key flows rather than every control.
- Follow README setup then use Start-CardShield.ps1 and Stop-CardShield.ps1 from the root. Local refs and prospective file scan found only examples, prompt code and decimal metrics. Keep ignored local resources private. Awaiting final review.

### Phase 10 follow-up - scoring latency

- SQL execution hooks found 32 statements per scored event under contention. Combined scoped inputs, staged the complete scored row once, reused active registry and webhook lookups, and retained ten pooled connections with the existing fifteen-connection ceiling. Final probe recorded 18 statements. No timing probes remain in the application.
- Fresh service repeats using the same ten clients and synthetic card measured HTTP p95 1186.79 and 1285.91 ms across 50 requests including the first burst. After one full warm-up wave, p95 was 554.57 and 598.48 ms across 100 measured requests. Target partially met. Keep first-burst and steady-state measurements separate.
- Latest regressions using the [documented commands](ACCEPTANCE.md) passed 61 backend tests, 40 React tests and five Edge tests. Verified the updated offline presentation. Isolated cluster stopped. No commit or push. Final review pending.
