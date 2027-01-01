# CardShield AI

Multi-tenant fraud detection and risk intelligence SaaS demonstration. All transactions, identities, decisions and payment actions are fictional and simulated. Not a payment processor or production fraud-control system.

**Phase 10 local verification** | [Acceptance and measured limits](docs/ACCEPTANCE.md) | [Offline presentation](docs/presentation.html) | [Six-minute demo and viva](docs/DEMO.md) | [API and synthetic request](docs/API.md) | [Architecture and ER diagrams](docs/ARCHITECTURE.md)

See [progress](docs/PROGRESS.md), [specification](docs/PRD.md), and [design decisions](docs/DECISIONS.md).

## Stack and prerequisites

- Windows PowerShell, Python 3.11, Node.js LTS/npm, Git, PostgreSQL (verified locally with 17.12).
- React (Create React App), FastAPI, SQLAlchemy, Alembic, scikit-learn, XGBoost, SHAP and Recharts. No Docker required.
- PostgreSQL binaries, private data, generated datasets and trained artifacts are intentionally not in Git.

## Presentation startup

For a fresh checkout follow steps 1-3 below first, including migrations, seed accounts and synthetic training. Keep MODEL_API_URL blank for the fully local path. Use the frontend's default loopback API. Build once from the project root with the following commands. npm ci replaces the frontend dependency directory, so reserve it for a clean installation or dependency refresh.

```powershell
Set-Location frontend
npm.cmd ci --no-audit --no-fund
npm.cmd run build
Set-Location ..
```

For each presentation use the following pair from the project root in PowerShell. Leave any unrelated apps on ports 3000 and 8000 alone. Close your own development servers first. Do not run the development steps 4-5 concurrently.

```powershell
.\Start-CardShield.ps1
# Open http://localhost:3000 after the readiness message.
# When finished
.\Stop-CardShield.ps1
```

The scripts run the compiled UI and API on loopback, check browser and database readiness and use a checkout-specific stop file. A pre-existing database remains running. With a bundled local cluster the start script records the postmaster identity before taking responsibility for shutdown. For an independently installed PostgreSQL service start it separately. Use the same -PgBin on both scripts for a custom binary location and -PgPort on start for a non-default local port matching the backend configuration. Inspect .cardshield-runtime locally on startup failure. Do not distribute logs, local mail, configuration, cluster directories or backups.

| Capability | Scope and limitation |
|---|---|
| Identity and investigation | Multi-bank role checks, simulated card controls, reports and human case dispositions |
| Scoring | Locally trained synthetic candidates require approval. Ten-client p95 was 1.187-1.286 s including the first burst and 0.555-0.598 s after a full warm-up wave. Allow for cold-start latency |
| Assistance | Retrieval and labelled local drafts work offline. Experimental autoencoder is separate from risk |
| SaaS | Simulated plans and quotas, restricted keys and signed in-process sandbox delivery. No payments or public delivery |
| Evidence | See the linked acceptance record for test boundaries, cold starts and recovery. [Synthetic screenshots](docs/screenshots/) |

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

Run migrations through 0008 before starting the application. Seeding is idempotent. The local enable script prompts for unique 12-128 character passwords and skips active accounts. Password entry is masked (you may not see characters appear); alternatively use `--gui` for masked Tkinter dialogs. No passwords are bundled or printed.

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
npm.cmd install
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

## Working features

| Phase | Implemented |
|---|---|
| 0 | Local PostgreSQL, API health, frontend and backend foundation, environment templates. |
| 1 | Tenant-aware database, composite foreign keys and uniqueness constraints, fictional Bank A/B seed data, separate platform role. |
| 2 | Registration/login/logout, refresh sessions, password reset, invitations, team and workspace management, profile, role navigation, audit records, landing/features/pricing/docs pages. |
| 3 | Fictional simulator (single/batch), CSV preview/import, API-key-authenticated ingestion, event idempotency, transaction filters/details/CSV export, shared features, model registry, local LR/RF and compatible external API scoring, fail-to-review. |
| 4 | Fraud detection list, alert acknowledgement, case queue/detail, reviewer assignment, human dispositions, notes/timeline, duplicate-case prevention; admin-only reopening. |
| 5 | Dashboard date/risk/merchant filters and drill-down, risk intelligence, merchant/device insights, tenant-scoped live monitor with pause, reconnect and deduplication. |
| 6 | Validation-calibrated XGBoost, separate Isolation Forest anomaly score, SHAP feature contributions, same-card/currency historical behaviour snapshots, custom rule conditions/preview/version history, approval/activation/rollback and model comparison. |

The platform administrator can see aggregate organisation status/usage, not tenant evidence. Customers see their own fictional cards, spending and alerts. They can freeze cards and dispute transactions. Staff can search fictional profiles and generate protected reports on eligible plans. Tenant navigation and API membership/role checks are separate. Rules can raise review level but never lower it; analysts can preview and admins manage immutable versions. Human closure requires a disposition and reason.

## Plans and sandbox integration

New workspaces start on Free. The two seeded banks use Enterprise Demo. Organisation administrators can use **Usage & plan** to see UTC monthly counts and simulate plan changes. Each change creates a zero-charge simulated invoice. Downgrades preserve prior usage. On Free and Professional, sync candidates in Models and approve the default logistic regression baseline before scoring. Missing approval routes activity to review.

1. Start FastAPI and React as above. Sign in as a seeded organisation administrator. Prepare fictional records in Simulator if necessary.
2. In **Developer portal**, create an expiring ingestion key. Store it privately when shown. Submit the example JSON to `POST /api/v1/transactions/ingest` with `Content-Type: application/json` and the key in `X-API-Key`. Keep the exact same body and event_key for a retry. A different body under that key returns 409.
3. Enable the events sandbox for success or the retry sandbox to exercise an initial simulated 503. Trigger a simulated transaction and use **Run due deliveries**. Alternatively, from backend in a separate PowerShell window run `.\.venv\Scripts\python.exe -m app.workers.webhooks` for two-second polling. Refresh history to inspect attempts. Stop the worker with Ctrl+C.
4. Both endpoints use an in-process HTTP mock. No webhook goes to an external host. Consumers deduplicate by event_id. The lowercase hex X-CardShield-Signature is HMAC-SHA256 using the displayed webhook secret as UTF-8 bytes over the X-CardShield-Timestamp Unix seconds, a period and the exact request body.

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
| 4:10-5:00 | Show Models comparison and activation history, then Custom rules preview/version history. Explain approval and rollback (perform only if a previous approved activation exists). Conclude with tenant isolation, demo-only thresholds and the simulated usage and developer portal. |

Actual scores and chart values depend on stored events and the selected model; do not promise a particular fraud score. A matched hold rule ensures at least review for a successfully scored event, and failure still requires review. Case decisions in the demo are fictional, not fraud ground truth.

## Local anomaly checks and investigation assistance

Start FastAPI normally after applying migration 0008. Its lifespan worker polls the tenant draft queue every two seconds. The webhook worker remains separate. No Gemini, TensorFlow, hosted embeddings or map tiles are needed.

- **Network & drift** shows up to 200 current-workspace events, a bounded card/merchant/device network and an illustrative fictional location diagram. Unknown locations are counted separately. Drift needs at least 40 events and compares equally sized recent and prior windows. Neither graph links nor geography establish fraud.
- **Knowledge base** accepts fictional UTF-8 .txt policies up to 64 KiB. An organisation administrator reads and approves each revision. Example policy text: “Duplicate charge case review requires a receipt.” In **AI assistant**, ask “How do I review a duplicate charge?” The local extractive assistant quotes matching passages with document and passage references, or abstains. Documents are untrusted text. No policy is executed.
- **AI assistant** also drafts a workspace report for users with report access. In **Case queue**, open a non-closed case and request a summary. Check the evidence, edit the text, then save a note or reject it. The human reviewer alone decides disposition. Recent draft requests survive reloads. Local drafts use fixed templates and stored evidence.
- **Optional autoencoder** uses the generated fictional transactions from baseline training. Run the following from the repository root after generating that dataset.

```powershell
.\backend\.venv\Scripts\python.exe -m machine_learning.training.autoencoder
```

Review [held-out metrics](machine_learning/evaluation/autoencoder_metrics.json) before choosing **Approve separate anomaly checks** under Network & drift as an Enterprise Demo administrator. Each new version requires approval. New transaction details then show reconstruction error separately. Missing or changed artifacts cannot replace the primary classifier. In the measured synthetic test, 47 of 146 fraud examples and 154 of 3,054 legitimate examples exceeded the threshold. This is an anomaly signal, not a fraud probability.

## Known limitations

- Fictional/demo data only; non-production ML metrics, not validated live fraud controls. The synthetic dataset is generated and not representative of real banks. Scores without valid calibration are model scores, not probabilities. Demo cutoffs are illustrative; hold/urgent cutoffs had zero XGBoost validation recall. Human review and explicit policy tuning remain necessary.
- The external API's exact nine-field schema and 14 categories were verified previously, with intermittent timeouts and no comparative performance metrics. Its 0-100 score is not scaled again. Invalid schema/response or timeout routes to review, not silent approval.
- Isolation Forest measures unusualness, not fraud probability; SHAP expresses association in raw-model units, not causal reasons. The labelled reference-perturbation fallback can be used if SHAP is unavailable. Cold SHAP import was approximately 7.9 seconds; reported classifier-only latency excludes that overhead and is not a production SLA.
- Behaviour history uses up to 20 strictly earlier same-card, same-currency events; sparse history limits its usefulness. No actual loss prevented, currency conversion or confirmed fraud inferred from a model score.
- WebSocket replay is tenant/session-scoped and deduplicated within a mounted monitor; browser reload starts a fresh recent window (25 events, up to 200 displayed). No external broker. Simulator batches up to 20, CSV import up to 100 rows/1 MB, exports up to 1,000 rows.
- Local-only HTTP, demo mail and in-process auth throttling; production HTTPS, secure cookies, explicit CORS, production mail/security/operational hardening outstanding. Keep `AUTH_COOKIE_SECURE=false` only for local development; hosted HTTPS requires secure cookies and an appropriate deployment design.
- Signed-in browser tests use isolated fictional data. See [progress](docs/PROGRESS.md) for current checks and limitations.

Secrets (`.env`), local mail, PostgreSQL files, raw/generated data, trained artifacts, virtual environments and dependencies stay out of Git.
