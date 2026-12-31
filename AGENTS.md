# CardShield AI - project rules

## Source of truth
- docs/PRD.md is the specification. Read ONLY the sections named in the current task (search by heading). Never re-read the whole file.
- Do not rename, drop or invent features. If the PRD is silent or contradicts itself, pick the smallest option, record it in docs/DECISIONS.md, and continue.

## Fixed stack
- Frontend: React.js (Create React App, JavaScript), react-router, Recharts, plain CSS
- Backend: Python 3.11, FastAPI, SQLAlchemy, Alembic, Pydantic
- Database: local PostgreSQL. No Docker.
- ML: scikit-learn, XGBoost, SHAP. TensorFlow, Gemini and pgvector are optional and must never be required to run the app.
- Folder structure: exactly PRD section 15.

## Non-negotiable
- Every tenant-owned table has organisation_id; every query filters by it; tenant is resolved server-side from membership or API key.
- Deny by default. Check role on every REST route and WebSocket.
- Money is NUMERIC, IDs are UUID, timestamps are UTC. API base path is /api/v1.
- Synthetic data only. No PAN, CVV, PIN or real identity data. Secrets in .env, never in Git.
- Label all payment actions, invoices and outcomes as simulated.
- Never fake metrics, data in dashboards, or test results. No placeholder buttons or TODO stubs.

## Working method
- Do only the current phase, then stop.
- Write tests with the code and run them. A phase is done only when they pass.
- After each phase update docs/PROGRESS.md (done, pending, run commands) in under 30 lines.
- Edit existing files; do not regenerate working code. Keep replies short.
