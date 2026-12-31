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

From backend: ` .\.venv\Scripts\python.exe -m pytest -q ` and ` .\.venv\Scripts\python.exe -m alembic current `. Alembic has no schema revisions until Phase 1.
From frontend: `npm test -- --watchAll=false` and `npm run build`.

Phase 0 implements only foundation; tenancy, fraud models and application workflows are not yet implemented. See docs/PRD.md and docs/PROGRESS.md.

## Project-local PostgreSQL (Windows)

The verified PostgreSQL 17.12 project-local installation places binaries in `.local-postgres/pgsql/bin`, the private data cluster in `.pgdata`, and the dedicated application's database connection in `backend/.env`. Run from the project root to start or stop the database:

```powershell
& .\.local-postgres\pgsql\bin\pg_ctl.exe -D .\.pgdata -l .\.local-postgres\postgres.log -o '-h 127.0.0.1 -p 5432' -w start
& .\.local-postgres\pgsql\bin\pg_ctl.exe -D .\.pgdata -m fast -w stop
```

The database listens only on localhost and is not installed as a system service. Start it before FastAPI; never overwrite the existing `backend/.env`. Keep `.pgdata`, the binaries and `.env` out of version control. `MODEL_API_URL` is an optional server-side setting for the external synthetic model; activation and model comparisons belong to the ML phase.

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

Public pricing shows fictional quotas; payment and quota enforcement are later phases. The platform role only sees organisation status and aggregate event counts. Tenant role navigation and every scoped API request are checked separately. Fraud scoring, transaction workflows and customer history are not yet implemented.
