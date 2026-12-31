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
