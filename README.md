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
