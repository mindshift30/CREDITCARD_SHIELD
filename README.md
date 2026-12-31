# CardShield AI

Multi-tenant fraud detection and risk intelligence SaaS demonstration. All transactions, identities, decisions and payment actions are fictional and simulated. Not a payment processor or production fraud-control system.

**Status:** Phases 0-6 complete; Phases 7-9 are not started. See [progress](docs/PROGRESS.md), [specification](docs/PRD.md), and [design decisions](docs/DECISIONS.md).

## Stack and prerequisites

- Windows PowerShell, Python 3.11, Node.js LTS/npm, Git, PostgreSQL (verified locally with 17.12).
- React (Create React App), FastAPI, SQLAlchemy, Alembic, scikit-learn, XGBoost, SHAP and Recharts. No Docker required.
- PostgreSQL binaries, private data, generated datasets and trained artifacts are intentionally not in Git.

## Run locally

Run the following from the project root (`C:\Users\HP\Downloads\CARDSHIELD-AI` on the original Windows installation). Keep the database, backend and frontend running while demonstrating the app.

### 1. Start PostgreSQL

For the existing project-local Windows installation:

```powershell
& .\.local-postgres\pgsql\bin\pg_isready.exe -h 127.0.0.1 -p 5432
# Only if PostgreSQL is not accepting connections:
& .\.local-postgres\pgsql\bin\pg_ctl.exe -D .\.pgdata -l .\.local-postgres\postgres.log -o '-h 127.0.0.1 -p 5432' -w start
```

The existing cluster listens on localhost; there is no system service. To stop this project-local database after stopping the app:

```powershell
& .\.local-postgres\pgsql\bin\pg_ctl.exe -D .\.pgdata -m fast -w stop
```

**Fresh clone:** install PostgreSQL and start its local server using your installation's service or cluster procedure. In an administrator's `psql` session create a dedicated account and database (choose a unique password interactively). Do not recreate an existing database.

```sql
CREATE ROLE cardshield LOGIN;
\password cardshield
CREATE DATABASE cardshield OWNER cardshield;
```

### 2. Configure and prepare the backend (first run or after updating dependencies)

From the project root:

```powershell
cd backend
if (!(Test-Path .venv\Scripts\python.exe)) { py -3.11 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env; notepad .env }
```

Set `DATABASE_URL` in `backend/.env` to the dedicated local database connection (URL-encode special characters in the password). Set a unique random `AUTH_SIGNING_KEY` of at least 32 characters. Existing installations must keep their existing configuration. On a new installation with the signing key blank, the following command fills it without displaying it:

```powershell
.\.venv\Scripts\python.exe -c "from pathlib import Path; import secrets; p=Path('.env'); s=p.read_text(); assert 'AUTH_SIGNING_KEY=\n' in s; p.write_text(s.replace('AUTH_SIGNING_KEY=\n','AUTH_SIGNING_KEY='+secrets.token_urlsafe(48)+'\n'))"
```

`MODEL_API_URL` is optional, server-side only; matching fictional inputs use the configured external API. Keep `CORS_ORIGINS` consistent with the frontend origin.

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.database.seed
.\.venv\Scripts\python.exe -m app.database.enable_seed_accounts
```

Migrations currently end at 0005; Phase 6 reuses the schema. Seeding is idempotent. The local enable script prompts for unique 12-128 character passwords and skips active accounts. Password entry is masked (you may not see characters appear); alternatively use `--gui` for masked Tkinter dialogs. No passwords are bundled or printed.

### 3. Prepare local model artifacts (first run; skip if already trained)

Return to the repository root:

```powershell
cd ..
.\backend\.venv\Scripts\python.exe -m machine_learning.training.train synthetic
.\backend\.venv\Scripts\python.exe -m machine_learning.training.advanced
```

Synthetic training generates 16,000 fictional events, evaluates Logistic Regression and Random Forest, and the advanced experiment trains XGBoost and Isolation Forest. This is setup time, not part of the five-minute demo. Candidate artifacts and their checksums are saved locally; in the app, use **Models > Sync locally trained candidates**, approve an evaluated candidate, then activate it. Registering an artifact does not activate it automatically.

The optional, separate anonymised PCA experiment requires `machine_learning/data/raw/creditcard.csv` (not distributed in Git):

```powershell
.\backend\.venv\Scripts\python.exe -m machine_learning.training.train anonymised
```

It is not compatible with the online synthetic feature schema and is never used for live scoring.

### 4. Start the backend (terminal 1)

From the project root:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

API health: http://127.0.0.1:8000/api/v1/health (200 if connected, 503 otherwise). Interactive API docs: http://127.0.0.1:8000/api/v1/docs.

### 5. Start the frontend (terminal 2)

From the project root in a separate PowerShell:

```powershell
cd frontend
npm install
if (!(Test-Path .env)) { Copy-Item .env.example .env }
npm start
```

Open http://localhost:3000. On subsequent runs, start PostgreSQL if stopped and use steps 4-5 (npm install only if dependencies changed). Restart any old backend/frontend process after code updates.

### Fictional demo accounts

Use the passwords you chose in step 2; none are committed. Each bank has independent customer, admin and analyst accounts.

| Role | Bank A email | Bank B email |
|---|---|---|
| Organisation admin | bank-a-organisation_admin@example.invalid | bank-b-organisation_admin@example.invalid |
| Fraud analyst | bank-a-fraud_analyst@example.invalid | bank-b-fraud_analyst@example.invalid |
| Customer | bank-a-customer@example.invalid | bank-b-customer@example.invalid |

Platform administrator: `platform-admin@example.invalid` (aggregate-only, no tenant card/customer access).

Password reset and invitations use private, ignored JSON files in `backend/.local-demo-mail`; open the appropriate single-use link privately and remove expired files. No real email is sent. Never supply PAN, CVV, PIN, real identities or actual payment information.

## Working features: Phases 0-6

| Phase | Implemented |
|---|---|
| 0 | Local PostgreSQL, API health, frontend and backend foundation, environment templates. |
| 1 | Tenant-aware database, composite foreign keys and uniqueness constraints, fictional Bank A/B seed data, separate platform role. |
| 2 | Registration/login/logout, refresh sessions, password reset, invitations, team and workspace management, profile, role navigation, audit records, landing/features/pricing/docs pages. |
| 3 | Fictional simulator (single/batch), CSV preview/import, API-key-authenticated ingestion, event idempotency, transaction filters/details/CSV export, shared features, model registry, local LR/RF and compatible external API scoring, fail-to-review. |
| 4 | Fraud detection list, alert acknowledgement, case queue/detail, reviewer assignment, human dispositions, notes/timeline, duplicate-case prevention; admin-only reopening. |
| 5 | Dashboard date/risk/merchant filters and drill-down, risk intelligence, merchant/device insights, tenant-scoped live monitor with pause, reconnect and deduplication. |
| 6 | Validation-calibrated XGBoost, separate Isolation Forest anomaly score, SHAP feature contributions, same-card/currency historical behaviour snapshots, custom rule conditions/preview/version history, approval/activation/rollback and model comparison. |

The platform administrator can see aggregate organisation status/usage, not tenant evidence. Customers currently have scoped access to their own transactions; the complete customer portal is Phase 7. Tenant navigation and API membership/role checks are separate. Rules can raise review level but never lower it; analysts can preview and admins manage immutable versions. Human closure requires a disposition and reason.

## Measured results and verification

Results recorded at Phase 6 completion in [PROGRESS.md](docs/PROGRESS.md); these are previous runs, not a fresh test run.

- Backend: **36 passed** (2 dependency deprecation warnings); frontend: **24 passed**; production build succeeded.
- Alembic 0005 head, no drift; real local SHAP smoke test passed for three classifiers. No new migration in Phase 6.
- Synthetic held-out F1: LR 0.5221, RF 0.4949, XGBoost 0.4805. XGBoost precision 0.4568, recall 0.5068, PR-AUC 0.5130, ROC-AUC 0.8358, classifier-only p95 14.58 ms.
- XGBoost validation Brier loss improved from 0.1138 to 0.0342; its validation hold/urgent cutoffs (61/81) had zero recall. Isolation Forest test PR-AUC 0.4012, 155/3200 unusual; not a fraud probability.
- Anonymised experiment (284,807 rows): LR F1 0.7752, RF 0.7943; separate experiment, not deployed.
- Detailed measured reports, distributions, thresholds and confusion matrices: [machine_learning/evaluation](machine_learning/evaluation/).

Selection and calibration use chronological validation only; test results are reporting, not automatic promotion. At Phase 6 completion both banks had local candidates but no explicitly active local model. The external API is preferred for compatible fictional input when configured; its comparative metrics are unknown.

## Five-minute live demo

**Before timing:** Start all services, enable your fictional accounts, train/sync local candidates, approve and activate one local model as Bank A admin. In Simulator, prepare fictional cards/merchants/devices if needed. Create a custom rule named e.g. "Demo high amount", enabled, amount >= 500, action hold; preview it using amount 700. Use only fictional data, and leave the simulator external option unchecked so the demo does not depend on network availability. Warm up local scoring once (the first SHAP import can take several seconds). Optionally approve a second local candidate in advance for model rollback demonstration.

| Time | Show and say |
|---|---|
| 0:00-0:40 | Sign in as Bank A admin. Show workspace, Dashboard and filters. "Each bank sees its own records; all values are simulated, in their own currencies." |
| 0:40-1:30 | Open Simulator in one tab and Live monitor in another under the same account. Pause the monitor, generate a fictional 700 INR event, resume; show the event once. "The stream catches up missed events without duplicate rows." |
| 1:30-2:15 | Open the new transaction details. Show score, SHAP contributions if scored, behaviour profile, anomaly score, and stored rule version/reason. "A model suggests risk; a rule can raise review, and an unavailable score routes to review." |
| 2:15-3:15 | Open Alerts or Case queue, select the linked case, assign a Bank A analyst, enter a fictional note, move to Investigating, and close with a human disposition and reason. "Only human review establishes the final label; changes are audited." |
| 3:15-4:10 | Return to Dashboard; filter/drill down to the transaction and inspect Risk intelligence and merchant/device summaries. Show the updated human-reviewed disposition, not a claimed financial loss prevented. |
| 4:10-5:00 | Show Models comparison and activation history, then Custom rules preview/version history. Explain approval and rollback (perform only if a previous approved activation exists). Conclude with tenant isolation, demo-only thresholds and planned Phase 7-9 features. |

Actual scores and chart values depend on stored events and the selected model; do not promise a particular fraud score. A matched hold rule ensures at least review for a successfully scored event, and failure still requires review. Case decisions in the demo are fictional, not fraud ground truth.

## Missing features and roadmap

| Phase | Not yet complete |
|---|---|
| 7 - Customer portal and reports | Full customer home/statistics, suspicious-transaction disputes and status tracking, simulated card freeze/unfreeze, customer search/history, extended settings/audit viewer, protected CSV/PDF report generation/downloads. Existing scoped transaction access and audit history are partial foundations. |
| 8 - SaaS, API keys and webhooks | Full plans/usage/quota management and simulated invoices, scoped API-key issuance/revocation UI, developer portal, outbox worker and signed webhook delivery/retry/private-network blocking, expanded platform administration. Ingestion quotas, idempotency and aggregate platform overview already exist. |
| 9 - Extensions | AI agents/summaries, tenant-scoped RAG assistant with injection protections, fictional geographic map, drift dashboard, network graph, background agent jobs, optional autoencoder and optional Gemini integration with non-LLM fallback. |

## Known limitations

- Fictional/demo data only; non-production ML metrics, not validated live fraud controls. The synthetic dataset is generated and not representative of real banks. Scores without valid calibration are model scores, not probabilities. Demo cutoffs are illustrative; hold/urgent cutoffs had zero XGBoost validation recall. Human review and explicit policy tuning remain necessary.
- The external API's exact nine-field schema and 14 categories were verified previously, with intermittent timeouts and no comparative performance metrics. Its 0-100 score is not scaled again. Invalid schema/response or timeout routes to review, not silent approval.
- Isolation Forest measures unusualness, not fraud probability; SHAP expresses association in raw-model units, not causal reasons. The labelled reference-perturbation fallback can be used if SHAP is unavailable. Cold SHAP import was approximately 7.9 seconds; reported classifier-only latency excludes that overhead and is not a production SLA.
- Behaviour history uses up to 20 strictly earlier same-card, same-currency events; sparse history limits its usefulness. No actual loss prevented, currency conversion or confirmed fraud inferred from a model score.
- WebSocket replay is tenant/session-scoped and deduplicated within a mounted monitor; browser reload starts a fresh recent window (25 events, up to 200 displayed). No external broker. Simulator batches up to 20, CSV import up to 100 rows/1 MB, exports up to 1,000 rows.
- Local-only HTTP, demo mail and in-process auth throttling; production HTTPS, secure cookies, explicit CORS, production mail/security/operational hardening outstanding. Keep `AUTH_COOKIE_SECURE=false` only for local development; hosted HTTPS requires secure cookies and an appropriate deployment design.
- Previous automated verification passed; manual signed-in end-to-end browser walkthrough remains unverified. No Phase 7-9 functionality is claimed as complete.

Secrets (`.env`), local mail, PostgreSQL files, raw/generated data, trained artifacts, virtual environments and dependencies stay out of Git.
