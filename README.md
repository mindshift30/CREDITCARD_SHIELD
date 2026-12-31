# CardShield AI

Multi-tenant fraud detection and risk intelligence SaaS demonstration. All financial activity and identities are fictional. Not a real payment processor.

## Phase 0: Windows local development

Prerequisites: Python 3.11, Node.js LTS, Git, and local PostgreSQL. No Docker. From a PostgreSQL administrator's psql session, create a dedicated login and an empty database. Use your own local password (do not commit it):

```sql
CREATE ROLE cardshield LOGIN;
\password cardshield
CREATE DATABASE cardshield OWNER cardshield;
```

From the project root in PowerShell:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (!(Test-Path .env)) { Copy-Item .env.example .env; notepad .env }
```

Set DATABASE_URL to the PostgreSQL account above (URL-encode special characters in the password). Start the API:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

From another terminal, in the project root:

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm start
```

Open http://localhost:3000. API health: http://127.0.0.1:8000/api/v1/health (200 when DB connects; 503 when unavailable). API docs: http://127.0.0.1:8000/api/v1/docs.

## Verify

From backend: ` .\.venv\Scripts\python.exe -m pytest -q ` and ` .\.venv\Scripts\python.exe -m alembic current `. Current migration is 0005 (Phase 5).
From frontend: `npm test -- --watchAll=false` and `npm run build`.

Phases 0-3 implement foundation, tenancy, transaction ingestion and baseline fraud scoring. See docs/PRD.md and docs/PROGRESS.md.

## Project-local PostgreSQL (Windows)

The verified PostgreSQL 17.12 project-local installation places binaries in `.local-postgres/pgsql/bin`, the private data cluster in `.pgdata`, and the dedicated application's database connection in `backend/.env`. Run from the project root to start or stop the database:

```powershell
& .\.local-postgres\pgsql\bin\pg_ctl.exe -D .\.pgdata -l .\.local-postgres\postgres.log -o '-h 127.0.0.1 -p 5432' -w start
& .\.local-postgres\pgsql\bin\pg_ctl.exe -D .\.pgdata -m fast -w stop
```

The database listens only on localhost and is not installed as a system service. Start it before FastAPI; never overwrite the existing `backend/.env`. Keep `.pgdata`, the binaries and `.env` out of version control. `MODEL_API_URL` is an optional server-side setting for the external synthetic model; Phase 3 validates the external contract and compares local baselines.

## Phase 2: local identity and workspaces

With PostgreSQL running, from the project root:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.database.seed
.\.venv\Scripts\python.exe -m app.database.enable_seed_accounts
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

The enable script prompts for each of the seven fictional seed accounts in an interactive PowerShell window. If terminal password input is inconvenient, run the same module with --gui for masked local dialogs (Tkinter required). Enter and confirm unique passwords (12–128 characters). It skips accounts already active, never prints passwords, and rejects remote databases or redirected input. No accounts are enabled automatically.

Keep AUTH_SIGNING_KEY in backend/.env (a unique random secret of at least 32 characters). For a new local installation, generate a key without displaying it using the command below **only if AUTH_SIGNING_KEY is not already configured**:

```powershell
.\.venv\Scripts\python.exe -c "from pathlib import Path; import secrets; p=Path('.env'); s=p.read_text(); assert 'AUTH_SIGNING_KEY=' not in s or 'AUTH_SIGNING_KEY=\n' in s; p.write_text(s.replace('AUTH_SIGNING_KEY=\n','')+'\nAUTH_SIGNING_KEY='+secrets.token_urlsafe(48)+'\n')"
```

In another terminal, from the project root, run `cd frontend` then `npm start`, and open http://localhost:3000. Use reserved fictional email domains such as example.invalid. Password reset and invitation links appear in backend/.local-demo-mail as local JSON files; open the appropriate link privately. These files contain single-use credentials, are ignored by Git, and must not be shared. Remove expired mail files manually. No real email or payment is sent.

Access tokens expire after ten minutes; refresh sessions are revocable and rotate on use. The refresh cookie is HttpOnly and SameSite Strict. Local HTTP is development-only; hosted use requires HTTPS, AUTH_COOKIE_SECURE=true, explicit CORS origins, and a production mail/security design (disable DEMO_MAIL_ENABLED).

Public pricing shows fictional quotas; Phase 3 enforces ingestion quotas. Payment remains a later phase. The platform role only sees organisation status and aggregate event counts. Tenant role navigation and every scoped API request are checked separately. Phase 3 adds transaction ingestion, scoped history and risk scoring.


## Phase 3: transactions and ML

With PostgreSQL running, from the project root, install requirements and apply the migration (restart any existing backend process first):

```powershell
cd backend
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
cd ..
.\backend\.venv\Scripts\python.exe -m machine_learning.training.train synthetic
.\backend\.venv\Scripts\python.exe -m machine_learning.training.train anonymised
```

The anonymised experiment requires the local ignored file machine_learning/data/raw/creditcard.csv; it is not used for online scoring. Raw/generated rows and joblib artifacts are excluded from Git. Aggregate measured reports are in machine_learning/evaluation. Synthetic training creates the dataset if required and saves local versioned artifacts. Start FastAPI and CRA using the Phase 2 commands. Sign in as an organisation admin and use Models to sync the local candidates if needed, approve an evaluated candidate and activate it. The simulator's external option uses the configured API only with validated compatible fictional fields; otherwise choose the local option. Failed scoring enters review rather than approval. The external score is already on a 0-100 scale. No real card data, PAN or CVV should be supplied.

Use Simulator for single/batch fictional events, CSV Import to download the template and preview up to 100 rows before importing, and Transactions for scoped filters, details and export. Use Models for actual measured local metrics. Case references now link to Phase 4 investigations; API-key issuance remains deferred. All demo thresholds and uncalibrated model scores are not production fraud/credit decisions.


## Phase 4: fraud investigations

With PostgreSQL running, stop and restart any old backend process after applying the migration:

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Start the frontend from its directory with npm start. Sign in as a fictional organisation admin or fraud analyst. Fraud detection shows stored predictions, review policy and human labels, and opens a duplicate-safe case. Case queue filters by state, severity, assignment and UTC creation dates. Case detail links transaction evidence, score, rule hits and timeline; assign an active tenant analyst, add fictional notes, move from Open to Investigating, optionally request Pending review, then close with a human disposition and reason. Pending review can return to Investigating; only an organisation admin can reopen Closed with a reason. Alerts supports unread/severity filters, acknowledgement and links to transaction/case. No real data, payments or automated fraud labels. Custom rules, geographic insights and reports are deferred.


## Phase 5: dashboard and live monitor

From backend with PostgreSQL running, update dependencies and schema, then restart FastAPI:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Run frontend npm start as before. Sign in as an organisation administrator or analyst. Dashboard filters by transaction date, risk and merchant; chart and metric links drill into matching transactions. Risk intelligence compares prediction buckets and stored scores with human dispositions. Merchant and device insights display volumes, flagged/unavailable counts and documented unusual signals. Values stay separate by currency. Live monitor authorizes a scoped WebSocket (Origin must match configured CORS origins), shows recent saved events, pauses and resumes from its cursor. Reconnect replays missed events and deduplicates UUIDs; full reload starts a fresh recent view. No customer or platform access to tenant analytics/stream.
