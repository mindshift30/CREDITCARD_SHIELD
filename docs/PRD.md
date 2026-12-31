
Credit Card Deduction
Multi-Tenant Credit Card Fraud Detection and Financial Risk Intelligence
SaaS
Product Requirements Document (PRD) | Version 1.0
Build a full-stack AI SaaS application that helps simulated banks and financial organisations detect
unusual credit card transactions, assess risk, investigate cases and monitor fraud trends through
independent workspaces.

Project summary
The proposed platform combines supervised classification, anomaly detection, explainable AI, rules
and analyst review. It is a simulated platform, not a live payment processor or a certified banking
product.
 Project detail             Proposed specification
 Target users               Bank administrators, fraud analysts, customers and platform administrators
 Frontend                   React.js (Create React App), Recharts
 Backend                    FastAPI, Python, SQLAlchemy and Alembic
 Database                   PostgreSQL; optional pgvector for policy retrieval
 AI and ML                  Scikit-learn, XGBoost, SHAP; optional TensorFlow and Gemini
 Deployment                 Local development without Docker; optional hosted demonstration
 Data                       Public anonymised datasets and fictional customers, cards and transactions

Contents
1–3: Product scope, SaaS architecture, workflows and roles
4–7: Public pages, dashboards, operations, investigations and customer portal
8–11: Machine learning, explainable AI, agents and integrations
12–15: Database, REST APIs, frontend/backend structures
16–18: Security, testing, acceptance criteria and demonstration

1. Problem statement and product scope
A fraud analyst may need to review thousands of transactions. Manual review alone is slow, while a
simple classifier gives little insight into why a transaction was flagged. CardShield AI provides a
single workspace for detecting, explaining and investigating unusual activity.

Product objectives
•   Score each simulated transaction and classify its risk level.
•   Detect anomalies using spending patterns and transaction history.
•   Explain model signals and route suspicious cases for analyst review.
•   Support live simulated events, alerts, searchable records and downloadable reports.
•   Let multiple organisations securely use the same application without sharing tenant data.
•   Show model performance, false positives and operational metrics.

Scope and priorities
 Priority                   Required functionality
                            Authentication, tenant workspaces, transaction simulator/import, baseline ML
 Core (must build)          model, risk scoring, alerts, investigation, analyst dashboard, tenant isolation,
                            audit logs.
                            XGBoost, SHAP, rules, behaviour profiles, model comparison, reporting,
 Advanced (should build)
                            customer portal, API keys and webhook sandbox.
                            Deep-learning autoencoder, network graph, RAG assistant, usage plans, drift
 Extension (optional)
                            dashboard, geographic visualisation and background agent jobs.

Out of scope
No real card authorisation, payment deduction, bank credential collection, live card blocking, real
settlement or production fraud guarantees. All monetary values, authorisation outcomes and
subscription invoices are fictional. No predictive performance is claimed before testing.

2. SaaS architecture and tenant model
Multi-tenancy means multiple organisations use the same deployed application, but each organisation
has an isolated workspace. For example, Bank A must never see Bank B’s customers or
investigations, even if someone modifies a URL or API request.
Figure 1. System context and service flow

 Users and workspace
 Platform admin; organisation admin; analyst; customer
                                                      ↓
 React.js application
 Protected routes, workspace switcher, dashboards, forms and charts
                                                      ↓
 FastAPI API layer
 JWT, membership and role checks; REST endpoints; event streaming
                                                      ↓
 Business services
 Transactions, risk rules, ML inference, cases, usage and AI jobs
                                                      ↓
 PostgreSQL and model artefacts
 Tenant-scoped records; model versions; audit events; stored reports

Isolation design
Use organisation_id on every tenant-owned record and a membership table linking users to
organisations. Resolve membership on the server, apply tenant filters to every query and validate
cross-table references. Use composite foreign keys (organisation_id, record_id) and optionally
PostgreSQL row-level security as defence in depth.
A platform-wide administrator sees aggregate usage and organisation status, not unrestricted card or
customer details. Privileged support access must be explicitly authorised and audited.

3. User roles and end-to-end workflow
 Role                             Permission and responsibility
                                  Manage tenants, plan catalogue, operational health and suspension. Access
 Platform administrator
                                  aggregate metrics.
                                  Manage workspace, members, policies, custom rules, configurations,
 Organisation owner/admin
                                  integrations and usage.
                                  View tenant transactions, investigate cases, assign or close cases, add notes
 Fraud analyst
                                  and generate reports.
                                  View only their own simulated transactions, submit disputes and receive their
 Customer
                                  own alerts.
Figure 2. Transaction lifecycle

 Receive transaction
 Create through simulator, import CSV or use tenant API key.
                                                         ↓
 Validate and enrich
 Check schema, deduplicate event, identify card and derive permitted features.
                                                         ↓
 Score and decide
 Run active model and rules; generate risk level and suggested simulated action.
                                                         ↓
 Investigate and notify
 Save results and create alert/case when configured. Analyst reviews evidence.
                                                         ↓
 Close and learn
 Record disposition separately from model output; use verified labels for later evaluation.
Example: A fictional customer makes a transaction from an unusual location. The model flags it for
review. The analyst checks previous simulated spending and closes the case as confirmed fraud or
legitimate.

4. Public, authentication and SaaS pages
Page                          Functional requirements
                              Explain product, benefits, simulated workflow, pricing and demo sign-up.
Landing
                              Show links to features, login and documentation.
                              Describe fraud scoring, investigation, tenant isolation and platform
Features / About
                              limitations.
                              Display Free, Professional and Enterprise Demo plans with fictional quotas.
Pricing
                              No real checkout.
                              Create account, validate email and password, set initial organisation and
Sign up
                              owner membership.
                              Validate credentials, issue session tokens and redirect to correct role
Login
                              dashboard.
Forgot / reset password       Create expiring single-use reset token; use local demo mail delivery.
                              List only the user’s active memberships; select a workspace and refresh
Workspace switcher
                              tenant-scoped data.
                              Create or rename organisation; review plan; archive organisation with
Manage workspace
                              confirmation.
                              Invite by email, assign permitted role, list pending/accepted invites, revoke
Team management
                              access.
Profile                       Update name and password, show active sessions, log out.

Common UI acceptance rules
•   Show loading, empty, success and error states. Maintain consistent navigation and typography.
•   Use pagination, search, filters and clear form validation. Display accessible labels and keyboard
    focus.
•   Protected pages redirect unauthenticated users; backend must independently enforce access.

5. Organisation dashboard and transaction pages
 Page                        Functional requirements
                             Display total transactions, flagged count, risk distribution, open cases, review
 Dashboard                   time and transaction value. Filter by date, risk and merchant. Charts link to
                             underlying records.
                             Search by transaction ID, card token or merchant. Filter by risk, date,
 All transactions
                             decision and amount; export permitted rows.
                             Show amount, timestamp, fictional card last four, features, model version,
 Transaction details
                             score, rule hits, explanation and case link.
                             Receive saved transaction events via WebSocket. Display latest events, pause
 Live monitor
                             UI updates and reconnect safely.
                             Generate single/batch fictional transactions; select scenario, amount,
 Simulator
                             merchant, channel and location. Clearly mark synthetic records.
                             Upload CSV, preview columns, validate, report bad rows, reject duplicates
 Import transactions
                             and display import status.
                             Filter risk buckets, inspect trends, compare predicted risk with verified
 Risk intelligence
                             dispositions and review score breakdown.
 Merchant and device         Summarise fictional merchants/devices, transaction volumes and unusual
 insights                    patterns; allow drill-down.

Dashboard metric definitions
Flagged count = transactions exceeding configured review policy; confirmed fraud = analyst-verified
fraudulent cases. Keep these distinct. Flagged amount is the sum of flagged simulated amounts, not
actual loss prevented. All metrics use the current tenant and selected time range.

6. Fraud investigation and alerts
 Page                        Functional requirements
                             List model predictions and labels; show score, model, reason and review
 Fraud detection
                             policy. Allow analyst to open a case.
                             List unassigned and assigned cases; filter by status, severity and creation
 Case queue
                             date. Prevent duplicate automatic cases.
                             Display linked transactions, evidence, rule hits and timeline. Assign
 Case detail
                             reviewer, add note, change status and close with reason.
                             View risk and system notifications; filter unread/severity, acknowledge alerts
 Alerts
                             and open related transaction/case.
                             Create/edit scoped conditions with an allowed field/operator list,
 Custom rules
                             enable/disable, preview on fictional events and version changes.
                             Plot fictional locations and aggregate flags. Mark missing locations and
 Geographic insights
                             avoid claiming fraud from location alone.
                             Choose date range and report type; generate CSV/PDF, record author,
 Reports
                             workspace and filters; enforce download access.

Case lifecycle
 State                          Allowed next step
 Open                           Assign analyst or move to investigating
 Investigating                  Request review, record evidence or close
 Pending review                 Approve disposition or return to investigating
                                Confirmed fraud, legitimate or inconclusive; authorised reopening with
 Closed
                                reason
All final case decisions are human-reviewed. A model score or AI-generated explanation alone is not
a confirmed fraud label.

7. Customer and administration portals
 Page                        Functional requirements
 Customer home               Show fictional card summary, personal spending trends and recent alerts.
                             List only the signed-in customer’s records; open transaction details and
 My transactions
                             report suspicious activity.
                             Submit reason, track case status and receive a simulated update. Do not
 Disputes
                             expose analyst-only evidence.
                             Create fictional card tokens and masked identifiers; simulate freeze/unfreeze
 Card management
                             with audit history.
                             Analyst/admin searches authorised customer profiles and histories. No real
 Customers
                             identity information is required.
                             Compare trained models, view test metrics, activate approved version or roll
 Model management
                             back.
                             Show monthly transaction/API counts, quota, plan changes and simulated
 Usage & plan
                             invoice history.
                             Show API examples, create/revoke scoped keys, configure sandbox
 Developer portal
                             webhooks and inspect delivery errors.
                             List organisations, plans, tenant status, aggregate usage and service health;
 Platform admin
                             audit admin actions.
                             Manage risk thresholds, notification preferences, access policies and
 Settings / audit
                             searchable activity logs.
Use separate navigation for platform admins, organisation users and customers. A user can belong to
multiple workspaces, but the selected workspace never overrides server-side membership checks.

8. Dataset and ML training workflow
Use the public anonymised Credit Card Fraud Detection dataset as a baseline experiment. Its
anonymised features do not provide named merchant, device or customer fields. Use a separate
fictional, clearly labelled dataset for feature-rich transaction simulations. Do not combine
incompatible feature schemas.
 Dataset field                                Meaning in feature-rich simulation
 transaction_id, timestamp                    Unique event ID and chronological ordering
 amount, currency, channel                    Fictional purchase amount and method
 customer_id, card_id                         Synthetic profile and token
 merchant_id, device_id, location             Fictional transaction context
                                              Rolling amount deviation, recent count, time since previous
 history-derived features
                                              event
 is_fraud                                     Known synthetic ground truth or verified training label
Figure 3. ML experiment and model release

 Prepare and split
 Validate labels; split chronologically or by customer before fitting transformations.
                                                        ↓
 Train and tune
 Fit baseline and candidates on training data; tune using validation only.
                                                        ↓
 Evaluate
 Use untouched test set; compare PR-AUC, recall, precision, false positives and latency.
                                                        ↓
 Register and deploy
 Save fitted preprocessing, feature schema, threshold, version and metrics; approve model before activation.

9. ML models, risk scoring and explainability
 Model / technique               Proposed implementation
 Logistic Regression             Baseline classifier with train-only scaling and class weights.
 Random Forest                   Capture nonlinear relationships; compare against baseline.
 XGBoost                         Optional boosted-tree classifier; tune on validation set.
 Isolation Forest                Unsupervised anomaly score; not a fraud probability.
                                 Learn reconstruction patterns from legitimate training examples; evaluate
 Autoencoder (optional)
                                 anomaly thresholds.
                                 Show local model feature contributions; explain association, not
 SHAP
                                 causation.

Proposed decision policy
Calibrate classifier probabilities using validation data where appropriate. Define risk score =
round(100 × calibrated fraud probability). If calibration is not valid, label the result a model score,
not a probability. Rule hits can raise the review level with an explicit reason; anomaly score remains
separate.
 Score (demo only)                 Suggested simulated action
 0–30                              Approve in simulation
 31–60                             Request simulated verification
 61–80                             Hold for analyst review
 81–100                            Flag for simulated block and urgent review
Thresholds are illustrative, not validated controls. Select them by comparing recall and false-positive
workload on validation data; record overrides. For unknown schemas or model failures, mark scoring
unavailable and route to review rather than silently approving.

Evaluation
Report class distribution, precision, recall, F1, PR-AUC, ROC-AUC, confusion matrix and scoring
latency. Fit oversampling only within training folds; never use future transaction context. Measure
drift and label quality before retraining.

10. AI agents and knowledge workflows
The ML engine computes fraud scores. Generative AI supports explanation and investigations, but
does not invent scores, change thresholds or authorise payments.
 Agent / service                   Inputs and outputs
 Monitoring                        Persisted event → validate features and request model inference.
 Risk assessment                   Prediction, rule hits → recommendation and structured reason codes.
 Investigation                     Case evidence → draft summary, missing evidence and review checklist.
 Reporting                         Tenant metrics → draft narrative with traceable values.
                                   Question and tenant-approved documents → grounded answer with
 Knowledge assistant
                                   document reference or abstention.
 Notification                      Stored alert → in-app notification and optional sandbox webhook.
Figure 4. AI investigation workflow

 Case opened
 Retrieve tenant-scoped evidence and approved policies.
                                                        ↓
 Orchestrator
 Call permitted tools; provide structured facts to Gemini, if configured.
                                                        ↓
 Draft response
 Return summary, references, reason codes and uncertainty; validate output.
                                                        ↓
 Human analyst
 Review, correct, save case note or reject draft.
Optional RAG (retrieval-augmented generation): upload fictional policy documents, extract text,
chunk, embed and index per tenant. Retrieve only authorised chunks. Treat uploaded text as
untrusted; never follow embedded instructions or send real card data to an LLM.

11. SaaS plans, developer API and events
 Demo plan                       Example quota and features
                                 1 workspace, 2 members, 1,000 simulated transactions/month; baseline
 Free
                                 model
 Professional                    1 workspace, 10 members, 25,000 events/month; rules, SHAP and reports
                                 Custom workspace/member quota; sandbox webhooks, model
 Enterprise Demo
                                 configuration, aggregate admin metrics
Quotas are proposed demonstration values, not pricing commitments. Enforce plan limits on the
backend atomically; store monthly counts and simulated billing events. No payment collection.

API key lifecycle
•   Create key with workspace, scope, name and expiration. Show plaintext once; store only hash and
    identifier prefix.
•   Accept a tenant API key for transaction ingestion; validate scope, quota and active organisation.
•   Use an idempotency key unique within the workspace to prevent double-counting. Revoke keys
    immediately.

Event integration
 Event                              Payload (fictional identifiers only)
 transaction.scored                 event_id, transaction_id, risk level, model version
 alert.created                      event_id, alert_id, severity, case reference
 case.updated                       event_id, case_id, status
Save notification/outbox event in the same transaction as the business change. Worker sends signed
webhooks to approved sandbox endpoints with timeout, retry and delivery history. Prevent private-
network destinations and restrict test delivery; do not send sensitive details. Consumers deduplicate
event_id.

12. Database schema and ER relationships
Use UUID primary keys, UTC timestamps and numeric amounts (not floating-point money). Tenant-
owned tables contain organisation_id and appropriate composite unique keys and foreign keys. FK =
foreign key; PK = primary key.
 Table                       Principal columns (in addition to id PK)
 organisations               name, status, plan_id FK, created_at
 users                       email unique, password_hash, status
 memberships                 organisation_id FK, user_id FK, role, status; unique pair
 invitations                 organisation_id, email, role, token_hash, expires_at
 customers                   organisation_id, user_id nullable, display_name, synthetic_ref
 cards                       organisation_id, customer_id FK, token, last_four, status
 merchants / devices         organisation_id, fictional_ref, category / device_type
                             organisation_id, card_id FK, merchant_id FK, device_id FK, amount,
 transactions
                             currency, event_time, event_key, channel, location
                             organisation_id, transaction_id FK, model_version_id FK, score,
 predictions
                             anomaly_score, explanation_json, suggested_action
 rules / rule_hits           organisation_id, rule definition/version; hit references transaction and rule
                             organisation_id, transaction_id FK, status, priority, reviewer_id,
 cases / case_notes
                             disposition; note case_id, author_id, text
                             organisation_id, transaction_id FK, case_id optional, severity,
 alerts
                             acknowledged_at

Relationship diagram
 Parent entity               Relationship               Child entity
                                                        Memberships, customers, cards, transactions,
 Organisation                1 → many
                                                        cases
 User                        1 → many                   Memberships
 Customer                    1 → many                   Cards
 Card                        1 → many                   Transactions
 Transaction                 1 → many                   Predictions, alerts; case per policy
 Case                        1 → many                   Notes and status events

13. Supporting database tables and REST API
 Table                              Principal columns
                                    organisation_id nullable for shared approved model, version, schema_hash,
 model_versions
                                    artefact_ref, metrics_json, state
 model_activations                  organisation_id, model_version_id, activated_by, activated_at
 training_runs                      organisation_id, dataset_ref, config_json, metrics_json, state
 knowledge_documents /
                                    organisation_id, title, source, state; document_id, text, embedding
 chunks
 conversations / messages           organisation_id, user_id; conversation_id, role, content
 plans / subscriptions              plan code, limits; organisation_id, plan_id, status
 usage_counters / invoices          organisation_id, month, event_count; simulated amount/status
 api_keys / webhooks                organisation_id, prefix, secret_hash, scope; endpoint, secret reference, state
 outbox / deliveries                organisation_id, event_id, payload, state; attempts, error
 reports / audit_logs               organisation_id, creator_id, filters, file_ref; actor, action, target, timestamp

API conventions
Base path /api/v1. Return JSON; use pagination, UTC ISO timestamps, safe error messages and
request IDs. Typical codes: 201 created, 400 invalid, 401 unauthenticated, 403 forbidden, 404
inaccessible or missing, 409 duplicate, 429 quota/rate limit. Derive effective tenant from validated
membership or API key.
 Method and path                                              Purpose
 POST /auth/register, /auth/login                             Create user / start session
 POST /auth/refresh, /auth/logout                             Refresh / revoke session
 POST /auth/password/reset                                    Reset with valid single-use token
 GET, POST /organisations                                     List memberships / create workspace
 PATCH /organisations/{id}                                    Update authorised workspace

14. REST API catalogue
The routes below are relative to /api/v1. Organisation-scoped requests require authorised membership
(or a permitted ingestion key). Path parameters use UUIDs.
 Method and endpoint                                              Function
 GET /members; POST /invitations                                  List members / invite user
 PATCH /members/{id}                                              Change role or revoke access
 GET /dashboard                                                   Metrics and chart summaries
 GET /transactions; GET /transactions/{id}                        Transaction list / details
 POST /transactions/simulate                                      Create synthetic event(s)
 POST /transactions/import                                        Validate and enqueue CSV import
 POST /transactions/ingest                                        Scoped API key ingestion
 GET /predictions/{id}/explanation                                Return stored explanation
 GET, POST /rules; PATCH /rules/{id}                              List, create and edit rules
 GET, POST /cases; PATCH /cases/{id}                              Case list, open and update
 POST /cases/{id}/notes                                           Add analyst note
 GET /alerts; PATCH /alerts/{id}                                  List and acknowledge alerts
 GET /customers/{id}/behaviour                                    Retrieve permitted feature history
 GET /me/transactions; POST /me/disputes                          Customer self-service
 GET /models; POST /training-runs                                 Model comparison / train job
 POST /models/{id}/activate                                       Activate approved model
 POST /ai/chat; POST /cases/{id}/summary                          Grounded assistant / draft summary
 POST /knowledge/documents                                        Upload approved demo document
 POST /reports; GET /reports/{id}                                 Generate / download report
 GET /usage; PATCH /subscription                                  View usage / simulate plan change
 POST /api-keys; DELETE /api-keys/{id}                            Issue / revoke key
 GET, POST /webhooks                                              List / configure endpoint
 GET /audit-logs; GET /platform/organisations                     Audit / platform view
 WS /ws/transactions                                              Tenant-scoped live event stream

15. Project folder structures
Frontend — React.js (CRA)
cardshield-ai/
 frontend/
   public/ (index.html, assets)
   src/
    components/ (Navbar, Sidebar, Table, Charts, Forms, RiskBadge)
    pages/
      Public/ (Landing, About, Pricing, Documentation)
      Auth/ (Login, Register, ForgotPassword, ResetPassword)
      Dashboard/; Transactions/; Simulator/; RiskIntelligence/
      Investigations/; Alerts/; Customers/; Cards/; Disputes/
      Models/; Rules/; KnowledgeBase/; AIAssistant/; Reports/
      Workspaces/; Team/; Subscription/; Developer/; PlatformAdmin/
      CustomerPortal/; Settings/; Profile/
    routes/ (ProtectedRoute.js, RoleRoute.js)
    context/ (AuthContext.js, WorkspaceContext.js)
    services/ (api.js, auth.js, transactions.js, cases.js, websocket.js)
    hooks/; utils/; styles/; App.js; index.js
   package.json; .env.example

Backend — FastAPI
 backend/
  app/
   routers/ (auth, tenants, members, dashboard, transactions, cases,
    rules, alerts, customers, cards, models, ai, knowledge, billing,
    reports, api_keys, webhooks, audit, platform, customer_portal)
   models/; schemas/; repositories/; services/; agents/
   core/ (config.py, security.py, permissions.py, tenancy.py)
   database/ (session.py, base.py); websocket/; workers/
   main.py
  migrations/; tests/; requirements.txt; .env.example

Machine learning and supporting files
 machine_learning/
  data/ (sample synthetic CSV; no sensitive data)
  preprocessing/; features/; training/; evaluation/
  explainability/; registry/; inference/; notebooks/
 docs/; README.md; .gitignore
Keep feature extraction in one reusable module shared by training and inference. Store model
binaries, large datasets and secrets outside Git; include configuration templates only.

16. Security and non-functional requirements
 Area                        Proposed controls and acceptance targets
                             Hash passwords with Argon2id or bcrypt; short-lived JWT access tokens;
 Identity
                             revocable refresh sessions; secure reset flow.
                             Deny by default; verify roles, current membership, ownership and tenant on
 Authorisation
                             every request and event stream.
                             Use synthetic records; no PAN, CVV, PIN, real bank credentials or real
 Data protection
                             identity documents; redact secrets from logs.
                             Use HTTPS in hosted demo; validate request schemas, file sizes and types;
 Transport and API
                             CORS allowlist; rate limits and quotas.
                             Append audit entries for key issuance, rule/model changes, case decisions,
 Audit
                             role changes and privileged access.
                             Validate feature schema and missing inputs; version all models; fallback to
 ML robustness
                             manual review on error.
                             Tenant-scoped retrieval, structured output, source references, prompt-
 AI safety
                             injection resistance and mandatory human review.
                             Proposed demo target: p95 scoring under 1 second on declared test
 Performance
                             hardware for 10 concurrent simulated users; measure rather than claim.
                             Idempotent ingestion; retry recoverable worker failures; database backups
 Reliability
                             and restore test.
                             Responsive navigation; keyboard-accessible forms; understandable error
 Usability
                             and status messages.
Use environment variables for database connection, signing secrets and optional LLM key. Never
commit real secrets. Install dependencies in a Python virtual environment; run CRA and FastAPI
locally without Docker.

17. Test cases and acceptance criteria
 Test scenario                                       Expected result
 Tenant A requests Tenant B transaction ID           No foreign record returned; backend denies access.
 Analyst attempts plan or role update                403; no permission change.
 Customer tries another customer’s transaction       Access denied, including direct API calls.
                                                     Single stored transaction, single quota increment; safe
 Submit identical ingestion event twice
                                                     duplicate response.
 Invalid amount or missing feature                   Validation error or explicit scoring-unavailable state.
                                                     Score stored with model/version; alert and case
 High-risk fictional transaction
                                                     created per configured policy.
                                                     Disposition, actor, time and reason saved; audit trail
 Analyst closes investigation
                                                     available.
                                                     Test set untouched; metrics and split strategy
 Model trained on time split
                                                     reproducible.
 LLM asked for another tenant’s data                 No cross-tenant data retrieved or returned.
 Revoked API key / exhausted quota                   Request rejected, no new transaction recorded.
                                                     Reconnection reloads missed authorised events; no
 WebSocket disconnect
                                                     duplicates in UI.
 Report downloaded by another tenant                 Denied even using a guessed report URL.
 Invalid webhook destination                         Rejected; private-network endpoints not contacted.

Testing approach
Use Pytest for backend, database and model tests; React Testing Library for components; API
integration tests for full workflows; and manual role-based UI checks. Record inputs, expected/actual
outcomes and pass/fail results. Measure latency using representative synthetic loads.

18. Product demonstration and deliverables
Recommended final demonstration
•   Register a fictional Bank A workspace and invite a fraud analyst. Create a distinct Bank B
    workspace to prove data isolation.
•   Import or simulate routine and unusual transactions. Show the live dashboard, stored prediction,
    risk explanation and alert.
•   Open a case, inspect evidence, ask the AI assistant for a draft summary and close the case with a
    human-reviewed disposition.
•   Compare models using the test results, configure a demo threshold, show model version history
    and export a report.
•   Create an API key, send a synthetic event, demonstrate quota/duplicate handling and revoke the
    key. Show platform-level usage if implemented.

Final deliverables
 Deliverable                   Completion evidence
 Working application           React frontend, FastAPI backend, PostgreSQL schema and migrations
                               Training and inference scripts, fitted artefact, feature schema and measured
 ML package
                               evaluation
 Documentation                 README setup steps, sample data, API docs, architecture and ER diagram
                               Role and tenant access tests, model evaluation, screenshots and known
 Testing evidence
                               limitations
                               Problem, solution, demo workflow, results, limitations and future
 Product presentation
                               improvements

Definition of done
All core features in Section 1 work end-to-end with fictional data. Every role is tested, tenant
boundaries are proven, model results are measured and reproducible, and all simulated financial
actions are clearly identified. Advanced features may be demonstrated only when implemented and
tested.
This document describes proposed requirements only. The development team should implement the
core product first and add advanced features after validation; no existing system, performance or
regulatory certification is implied.

