# Architecture and data ownership

```mermaid
flowchart LR
  UI[React browser] -->|HTTP and ticketed WebSocket| API[FastAPI]
  Client[Fictional importer] -->|Scoped key| API
  API --> Auth[Session, membership, role and plan]
  Auth --> Service[Transaction and case services]
  Service --> Models[Approved local model and rules]
  Service -. optional validated features .-> Adapter[Model API]
  Service -->|Atomic writes| PG[(PostgreSQL)]
  API -->|Scoped queries| PG
  PG --> Jobs[Draft worker]
  Jobs -->|Recheck access and save draft| PG
  PG --> Dispatch[Outbox dispatch]
  Dispatch --> Sandbox[In-process signed sandbox]
  Train[Synthetic chronological training] --> Registry[Checksummed local artifacts]
  Registry --> Models
```

The browser holds short-lived access credentials in memory. A refresh cookie supports reload. A workspace selector supplies context and the server verifies it. Platform administration reads aggregate usage. Scoring failures route to review. A background draft is separate from case evidence until a reviewer accepts it.

## Logical ER diagram

```mermaid
erDiagram
 USER ||--o{ AUTH_SESSION : authenticates
 USER ||--o{ MEMBERSHIP : joins
 ORGANISATION ||--o{ MEMBERSHIP : grants
 PLAN ||--o{ ORGANISATION : limits
 ORGANISATION ||--o{ USAGE_COUNTER : meters
 ORGANISATION ||--o{ CUSTOMER : owns
 CUSTOMER ||--o{ CARD : holds
 CARD ||--o{ TRANSACTION : records
 MERCHANT ||--o{ TRANSACTION : receives
 DEVICE ||--o{ TRANSACTION : originates
 TRANSACTION ||--o| PREDICTION : scored
 MODEL_VERSION ||--o{ PREDICTION : identifies
 TRANSACTION ||--o{ ALERT : flags
 TRANSACTION ||--o{ CASE : investigated
 CASE ||--o{ CASE_NOTE : contains
 ORGANISATION ||--o{ AGENT_JOB : queues
 ORGANISATION ||--o{ KNOWLEDGE_DOCUMENT : approves
 KNOWLEDGE_DOCUMENT ||--o{ CHUNK : indexes
 ORGANISATION ||--o{ REPORT : protects
 ORGANISATION ||--o{ API_KEY : issues
 ORGANISATION ||--o{ WEBHOOK : configures
 OUTBOX_EVENT ||--o{ DELIVERY : schedules
 WEBHOOK ||--o{ DELIVERY : targets
 ORGANISATION ||--o{ AUDIT_LOG : traces
```

This diagram groups the central relationships. See [schema](../backend/app/models/schema.py) and Alembic migrations for physical names, composite tenant references, constraints and association tables. Monetary values use decimals and times use UTC. The local PostgreSQL backup covers relational records only. Recreate the model files separately and retain the matching checksums. Never share the database, private mail, environment files or runtime logs as submission materials.
