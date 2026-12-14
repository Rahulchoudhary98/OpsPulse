# OpsPulse System Architecture

## 1. Design Objectives

- Reliable telemetry ingestion under intermittent connectivity.
- Durable asynchronous processing.
- Idempotent event handling.
- Configurable and explainable rule evaluation.
- Operational visibility and incident management.
- Simple, reproducible deployment.

## 2. Component Architecture

```mermaid
flowchart LR
    subgraph Edge
        D[Simulated Devices]
        B[(SQLite Buffer)]
        D --> B
    end

    subgraph Application
        A[FastAPI]
        E[Event Worker]
        O[Offline Worker]
        N[Notification Worker]
        S[SSE Stream]
    end

    subgraph Persistence
        P[(PostgreSQL)]
    end

    subgraph Presentation
        G[Nginx]
        U[React Dashboard]
    end

    B --> A
    A --> P
    P --> E
    E --> P
    P --> O
    O --> P
    P --> N
    N --> P
    P --> S
    U --> G
    G --> A
    S --> G
    G --> U
```

## 3. Event Processing Sequence

```mermaid
sequenceDiagram
    participant D as Device Simulator
    participant A as Ingestion API
    participant P as PostgreSQL
    participant W as Event Worker
    participant N as Notification Worker

    D->>D: Persist telemetry in SQLite
    D->>A: Submit telemetry batch
    A->>A: Validate event
    A->>P: Insert event and processing job
    P-->>A: Commit transaction
    A-->>D: Accepted or duplicate
    D->>D: Remove acknowledged record
    W->>P: Claim processing job
    W->>W: Evaluate configured rules
    W->>P: Persist incident, evidence and outbox
    W->>P: Complete job in transaction
    N->>P: Claim notification
    N->>N: Simulate notification delivery
    N->>P: Mark notification sent
```

## 4. Database Model

```mermaid
erDiagram
    DEVICES ||--o{ EVENTS : produces
    DEVICES ||--o{ INCIDENTS : experiences
    DEVICES o|--o{ RULES : scopes
    EVENTS ||--o| PROCESSING_JOBS : schedules
    RULES ||--o{ INCIDENTS : triggers
    INCIDENTS ||--o{ INCIDENT_EVENTS : contains
    EVENTS ||--o{ INCIDENT_EVENTS : contributes
    INCIDENTS ||--o{ NOTIFICATION_OUTBOX : generates
```

## 5. Processing Job Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Pending
    Pending --> Processing: Claim
    Processing --> Completed: Successful transaction
    Processing --> Pending: Retryable failure
    Processing --> Pending: Expired lease with retries remaining
    Processing --> Failed: Attempts exhausted
    Completed --> [*]
    Failed --> [*]
```

## 6. Incident Lifecycle

```mermaid
stateDiagram-v2
    [*] --> Open: Rule matched
    Open --> Open: Additional evidence
    Open --> Acknowledged: Operator acknowledgement
    Acknowledged --> Acknowledged: Additional evidence
    Open --> Resolved: Operator resolution
    Acknowledged --> Resolved: Operator resolution
    Resolved --> [*]
```

Repeated qualifying events update the active incident rather than creating duplicate active incidents.

Previously processed event evidence is recognised during replay. A new qualifying event may create a new incident after the previous incident is resolved.

## 7. Consistency Guarantees

- Atomic event and processing-job persistence.
- Unique event identifiers.
- Transactional incident generation and job completion.
- Database-enforced active incident uniqueness.
- Durable notification outbox.
- Lease-based worker ownership.
- Bounded retries and explicit terminal failure states.

The processing model is at-least-once with idempotent database effects. Universal exactly-once external delivery is not guaranteed.

## 8. Scalability

The current implementation prioritises simplicity and correctness.

Future scaling opportunities include:

- Multiple concurrent event workers.
- Batched ingestion transactions.
- Efficient bulk job claiming.
- Database indexing and partitioning.
- Dedicated message broker when workload requirements justify additional infrastructure.
- Shared real-time event distribution.
- Incremental offline-device monitoring.

Performance measurements and limitations are documented separately.

## 9. Deployment

Docker Compose runs PostgreSQL, FastAPI, the event worker, offline worker, notification worker and Nginx frontend.

The simulator is enabled through an optional Compose profile.

Named volumes persist PostgreSQL and simulator data. Nginx provides same-origin API access and unbuffered SSE proxying, with dynamic Docker DNS resolution.

The deployment is intended for local demonstration and technical evaluation rather than unrestricted public production use.