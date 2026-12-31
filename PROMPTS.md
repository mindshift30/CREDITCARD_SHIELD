# CardShield AI - Antigravity prompts

## Setup (once)
1. Install Python 3.11, Node.js LTS, PostgreSQL and Git.
2. Create an empty folder `cardshield-ai`. Put `AGENTS.md` in its root and `PRD.md` in `docs/`.
3. Create an empty PostgreSQL database called `cardshield`.
4. Open the folder in Antigravity.

## How to run
- One prompt per NEW conversation. This keeps old chat history from using up quota.
- Use Planning mode, check the plan, then approve it.
- Test the result, then `git commit` before the next prompt.

## Prompt 0 - Foundation
Read AGENTS.md and docs/PRD.md sections 1, 2 and 15. Create the folder structure, FastAPI app with a /api/v1/health route, CRA app, config, database session, Alembic, .env.example files, .gitignore and README run steps. Verify both apps start and the database connects. Stop.

## Prompt 1 - Database
Phase 1. Read PRD sections 12, 13 and 14 (table list). Create all SQLAlchemy models and Alembic migrations, with composite tenant foreign keys and unique constraints. Add a seed script with two fictional organisations (Bank A, Bank B), all four roles, and sample customers and cards. Test migrations and cross-tenant constraint rejection. Stop.

## Prompt 2 - Auth and tenancy
Phase 2. Read PRD sections 2, 3, 4 and 16. Build backend and frontend for register, login, refresh, logout, password reset (local demo mail), active sessions, invitations, team management, workspaces, profile, role routes and audit logging. Build the public Landing, Features/About, Pricing and Documentation pages and a shared layout with a separate navigation per role. Test role and tenant isolation. Stop.

## Prompt 3 - Transactions and baseline ML
Phase 3. Read PRD sections 5, 8, 9 and 14 (testing rows on ingestion). Build the simulator, CSV import, transaction list and details, shared feature module, synthetic dataset generator, Logistic Regression and Random Forest training with a chronological split, model registry and risk scoring with the demo thresholds. Run the Credit Card Fraud Detection public dataset as a separate experiment from machine_learning/data/raw/creditcard.csv. If the file is missing, tell me. Report real metrics. Scoring failure must route to review. Stop.

## Prompt 4 - Investigation and alerts
Phase 4. Read PRD sections 6 and 17. Build alerts, case queue, case detail, the exact case lifecycle, notes, timeline, dispositions, duplicate-case prevention and fraud detection page. Test invalid state changes and audit entries. Stop.

## Prompt 5 - Dashboard and live monitor
Phase 5. Read PRD section 5. Build the dashboard with filters and drill-down, risk intelligence, merchant and device insights, and the tenant-scoped WebSocket live monitor with pause and reconnect without duplicates. Stop.

## Prompt 6 - Advanced ML and rules
Phase 6. Read PRD sections 6 (custom rules), 7 (model management) and 9. Add XGBoost, probability calibration, Isolation Forest, SHAP explanations, behaviour profiles, custom rules with versioning and preview, model comparison, activation and rollback. Stop.

## Prompt 7 - Customer portal and reports
Phase 7. Read PRD sections 6 (reports) and 7. Build the customer home, my transactions, disputes, card management with simulated freeze, customer search, settings, audit viewer and CSV/PDF reports with protected downloads. Test that customers and other tenants cannot access data. Stop.

## Prompt 8 - SaaS, API keys and webhooks
Phase 8. Read PRD sections 7, 11, 14 and 17. Build plans and atomic quotas, usage and simulated invoices, scoped API keys, idempotent ingestion, outbox worker, signed webhooks with retry and private-network blocking, developer portal and platform admin. Stop.

## Prompt 9 - Extensions (only after 0-8 work)
Phase 9. Read PRD sections 6 (geographic insights), 9 and 10. Add the AI agents and summaries, tenant-scoped RAG assistant, geographic map, drift dashboard, network graph, background agent jobs and an optional autoencoder. Gemini must be optional with a non-LLM fallback. Test prompt injection and cross-tenant retrieval. Stop.

## Prompt 10 - Final audit
Read PRD sections 14, 16, 17 and 18. Make a table of every requirement and endpoint: Done, Partial or Missing, with the file or test as proof. Run all tests in section 17, measure p95 scoring latency, fix failures, and finish the README, API docs, ER diagram and demo script. List known limitations honestly.

## When something breaks
Phase N failed. Steps: <what I did>. Expected: <result>. Got: <full error>. Find the root cause, fix only that, add a test and rerun. Do not refactor other code.
