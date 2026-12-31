# Progress

## Phase 0 - Foundation COMPLETE
- CRA/FastAPI foundation, health and PostgreSQL 17.12 project-local binaries/cluster verified; env templates, Alembic and README setup. No system service.
- Backend 4 tests, frontend 3 tests and production build passed; live health and database connected. MODEL_API_URL confirmed 0-100; no fabricated external metrics.

## Phase 1 - Database COMPLETE
- 34 SQLAlchemy tables, Alembic 0001, composite tenant FK/unique constraints, platform administrator separate from memberships; seed Bank A/B, seven users, four customers/cards; external candidate per tenant.
- Backend 12 tests passed; migration round-trip, seed idempotency, database constraints and no drift verified.

## Phase 2 - Identity and tenancy COMPLETE
- Argon2id, JWT/rotating revocable refresh sessions, profile/reset/invitations, team/workspaces, scoped role routes, audit logs and public pages; platform aggregate-only.
- Alembic 0002: 37 tables, no drift. Backend 18 tests, frontend 9 tests and production build passed. Local seed-password provisioning (terminal or --gui), no hard-coded passwords.
- Local-only mail and signing key ignored; production HTTPS, secure cookies, mail and auth throttling hardening remain necessary.

## Phase 3 - Transactions and baseline ML COMPLETE
- Alembic 0003 applied, no drift; PostgreSQL running. Tenant-scoped simulator, CSV preview/import, authenticated API-key ingestion, transaction filters/export/details, shared features, risk scoring and model registry implemented.
- Synthetic: 16,000 generated rows; anonymised raw creditcard.csv: 284,807 rows, separate experiment. Chronological 60/20/20 splits (ties kept together), train-only preprocessing, validation F1 threshold. Aggregate measured metrics, confusion matrices, class balance and latency in machine_learning/evaluation/*_metrics.json.
- Synthetic test F1: LR 0.5221, RF 0.4949; anonymised LR 0.7752, RF 0.7943. Local SHA256-versioned candidates registered for both seeded banks; organisation admin approval/activation required. Scores uncalibrated; demo cutoffs are not production policy.
- MODEL_API_URL: exact nine-field schema and 14 categories verified; fictional live score 2/100, 3.478s including contract check. Intermittent timeout observed; bounded timeout, strict response checks, review on failure, no automatic approval; external metrics unknown.
- Backend 24 tests passed (2 deprecation warnings); frontend 12 tests passed (Router future warnings), production build passed. Tests include tenant/customer scope, ingestion/idempotency, CSV, review and local model activation/scoring.
- Raw CSV, generated dataset and model artifacts excluded from Git; no raw rows committed. README includes reproducible training and startup.
- Phase 4 not started. Later workflows include case management UI, rule engine, API key issuance and production-hardening; current case references are IDs.
