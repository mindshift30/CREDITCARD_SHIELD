# Progress

## Phase 0 — Foundation COMPLETE
- PRD section 15 directory structure, CRA status UI, FastAPI health, config, database session, Alembic, env templates, README and tests created.
- PostgreSQL 17.12 project-local Windows binaries installed; official SHA256 verified. Dedicated cardshield database/role created; SQLAlchemy query passed. Localhost-only, no system service.
- Backend pytest: 4 passed, 1 dependency deprecation warning; `python -m alembic current` passed with no schema revisions yet.
- Live FastAPI with actual PostgreSQL: HTTP 200, status ok, database connected, simulated true.
- Frontend npm installed; webpack 5.101.3 override; lockfile exists; CRA 3/3 tests passed; production build successful; live CRA HTTP 200.
- MODEL_API_URL loaded from backend/.env; external API health and synthetic score 0.0 verified; user confirmed 0–100 score. Integration/baselines specified in DECISIONS.md, not activated or trained yet.
- Run local PostgreSQL, backend and frontend per README.md. Verification servers stopped safely; existing files preserved.

## Phase 1 - Database COMPLETE
- PRD sections 12-14 and 3: 34 SQLAlchemy application tables; Alembic revision 0001 applied to local PostgreSQL.
- UUID identities, timezone-aware timestamps, numeric money, composite tenant foreign keys and unique constraints; shared approved models use explicit scope validation.
- Platform administrator is separate from tenant roles; no seeded tenant memberships for the platform administrator. API-level access enforcement is pending Phase 2.
- Idempotent fictional seed: Bank A and Bank B; 7 users (one platform administrator), 6 memberships, 4 customers, 4 tokenised cards. No usable login passwords or real card data.
- External MODEL_API_URL registered as one unactivated candidate per fictional tenant; no fabricated metrics or scoring. Baseline training and model activation remain pending.
- Backend pytest: 12 passed, 1 dependency deprecation warning; isolated upgrade/downgrade/re-upgrade, tenant FK/unique checks, shared scope and seed idempotency passed.
- Live database: Alembic 0001 (head), no schema drift; seed executed twice and verified.
- Run PostgreSQL per README; from backend: .\.venv\Scripts\python.exe -m alembic upgrade head; .\.venv\Scripts\python.exe -m app.database.seed; .\.venv\Scripts\python.exe -m pytest -q

## Phase 2 - Identity and tenancy COMPLETE
- Argon2id passwords, signed short-lived JWT, rotating revocable refresh sessions, profile and password changes; local reset and single-use invitation mail, team/workspace management and audit records.
- Separate platform/admin/analyst/customer navigation, protected routes and server-side scope checks; platform access limited to organisation status and aggregate usage. Public Landing, Features/About, Pricing, Documentation and system status pages.
- Alembic 0002 (head) applied: 37 application tables, no drift; localhost health 200, protected routes 401 without auth. Seven seed accounts remain disabled; interactive local provisioning script added and redirected input refused.
- Backend 18 tests passed (2 deprecation warnings); frontend 9 tests passed (React Router deprecation warnings); production build compiled. Tests cover role/tenant isolation, revocation, refresh, invitations, reset and migration round-trip.
- Run PostgreSQL per README; from backend: .\.venv\Scripts\python.exe -m app.database.enable_seed_accounts (type unique passwords locally), then uvicorn per README; frontend npm start.
- Signing key and local demo mail excluded from Git. Hosted HTTPS/secure cookies and production mail/rate limiting require deployment hardening; no real payment processing.
- Pending: Phase 3 and subsequent transaction, ML and other workflows. No Phase 3 work started.
