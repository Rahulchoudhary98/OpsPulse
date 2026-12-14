# OpsPulse — Real-Time Fleet Operations Platform

A resilient, event-driven operations platform for monitoring distributed devices, processing telemetry, evaluating configurable rules, managing incidents and delivering operational notifications.

Developed as a Forward Deployed Engineer technical assignment for Appscrip.

## Overview

Distributed devices frequently operate under unreliable network conditions. Telemetry may arrive late, arrive multiple times, contain malformed data or accumulate locally during connectivity failures.

OpsPulse addresses these challenges through durable ingestion, asynchronous processing, configurable rule evaluation, incident deduplication and real-time operational visibility.

The system prioritises reliability, explainability, operational simplicity and recoverability.

## Key Features

- Single-event and batch telemetry ingestion.
- UUID-based event deduplication.
- Validation of malformed telemetry.
- Support for delayed and out-of-order events.
- Durable PostgreSQL-backed processing queue.
- Configurable threshold, event-type and missing-reporting rules.
- Incident creation, acknowledgement and resolution.
- Incident evidence and rule evaluation details.
- Transactional notification outbox with retries.
- Worker lease recovery following interrupted processing.
- Real-time React dashboard using Server-Sent Events.
- Persistent SQLite-backed device simulator.
- Structured logging and health/readiness endpoints.
- Docker Compose deployment.

## Technology Stack

| Component | Technology |
|---|---|
| Backend | Python, FastAPI, Pydantic |
| Database | PostgreSQL 16 |
| Database connectivity | Psycopg 3 |
| Processing queue | PostgreSQL |
| Frontend | React, TypeScript, Vite |
| Visualisation | Recharts |
| Real-time communication | Server-Sent Events |
| Reverse proxy | Nginx |
| Simulator | Python, SQLite, HTTPX |
| Testing | Pytest |
| Deployment | Docker Compose |

## Architecture

OpsPulse uses a modular backend with independently running processing workers.

```mermaid
flowchart TD
    SIM[Device Simulator] --> BUFFER[SQLite Persistent Buffer]
    BUFFER --> API[FastAPI Ingestion API]
    API --> DB[(PostgreSQL)]
    DB --> EW[Event Processing Worker]
    EW --> RE[Rule Engine]
    RE --> IS[Incident Service]
    IS --> DB
    DB --> NW[Notification Worker]
    NW --> NP[Simulated Notification Provider]
    DB --> OW[Offline Monitoring Worker]
    OW --> DB
    DB --> SSE[SSE Endpoint]
    UI[React Dashboard] --> NG[Nginx]
    NG --> API
    SSE --> NG
    NG --> UI
```

Telemetry and processing jobs are persisted transactionally. Workers claim durable jobs, evaluate rules and generate incidents. Notification requests are stored in an outbox before asynchronous delivery.

The frontend receives change notifications through SSE and refreshes authoritative state through REST APIs.

## Quick Start

### Prerequisites

- Docker Desktop or Docker Engine.
- Docker Compose.
- Git.

### 1. Clone the repository

```bash
git clone <repository-url>
cd OpsPulse
```

### 2. Configure the environment

Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Linux/macOS:

```bash
cp .env.example .env
```

### 3. Start the platform

```bash
docker compose up -d --build
```

PostgreSQL automatically initialises the schema and default rules when using a fresh database volume.

### 4. Start the device simulator

```bash
docker compose --profile simulation up -d simulator
```

### 5. Access the application

| Service | URL |
|---|---|
| Operations dashboard | http://localhost:8080 |
| API documentation | http://localhost:8000/docs |
| Health endpoint | http://localhost:8080/health |
| Readiness endpoint | http://localhost:8080/ready |
| SSE stream | http://localhost:8080/api/v1/stream |

### Stop the application

```bash
docker compose --profile simulation down
```

Database and simulator volumes are preserved.

Do not use `docker compose down -v` unless intentionally deleting persisted application data.

## Default Rules

| Rule | Condition | Severity |
|---|---|---|
| High Temperature Alert | Temperature exceeds 80°C | Critical |
| Motor Failure Alert | motor_failure event received | Critical |
| Device Offline Alert | No reporting for 120 seconds | Warning |

Rules can be configured through the dashboard or management API.

## API Overview

| Method | Endpoint | Purpose |
|---|---|---|
| POST | /api/v1/devices | Register device |
| GET | /api/v1/devices | List devices |
| GET | /api/v1/devices/{id} | Retrieve device |
| POST | /api/v1/events | Ingest telemetry |
| POST | /api/v1/events/batch | Ingest telemetry batch |
| GET | /api/v1/events | Query events |
| GET | /api/v1/rules | List rules |
| POST | /api/v1/rules | Create rule |
| PUT | /api/v1/rules/{id} | Update rule |
| PATCH | /api/v1/rules/{id}/enabled | Enable or disable rule |
| GET | /api/v1/incidents | List incidents |
| GET | /api/v1/incidents/{id}/evidence | Investigate incident |
| POST | /api/v1/incidents/{id}/acknowledge | Acknowledge incident |
| POST | /api/v1/incidents/{id}/resolve | Resolve incident |
| GET | /api/v1/dashboard/stats | Retrieve operational metrics |
| GET | /api/v1/stream | Subscribe to real-time updates |

Interactive API documentation is available through Swagger UI.

## Reliability Design

### Durable Ingestion

An accepted event and its processing job are created in the same database transaction. Unique event identifiers prevent duplicate ingestion.

### Worker Recovery

Workers claim jobs using PostgreSQL row locking and SKIP LOCKED. Time-limited leases and ownership tokens support recovery of abandoned jobs and prevent stale workers from completing reclaimed jobs.

### Incident Deduplication

A partial unique database index prevents multiple active incidents for the same device and rule. Incident evidence records preserve contributing events and evaluation details.

### Notification Reliability

Notification requests are persisted in a transactional outbox. Failed delivery attempts use bounded exponential backoff with jitter.

Notification delivery is simulated. External provider integration and provider-side idempotency are future improvements.

### Device Buffering

The simulator persists unsent telemetry in SQLite before attempting delivery. Buffered telemetry survives simulator restart and is replayed after connectivity restoration.

### Real-Time Recovery

The dashboard uses SSE change notifications, automatic reconnection and periodic state refresh. REST APIs remain the authoritative source of application state.

## Performance Results

Benchmarks were executed locally using Docker Compose with one event-processing worker and simulated fleets.

| Metric | Normal | High | Burst |
|---|---:|---:|---:|
| Devices | 20 | 50 | 100 |
| Nominal events/sec | 20 | 50 | 200 |
| Accepted events | 970 | 2,357 | 6,703 |
| Observed events/sec | 15.65 | 38.14 | 108.24 |
| Average latency | 278 ms | 331 ms | 5,919 ms |
| P95 latency | 503 ms | 564 ms | 9,699 ms |
| P99 latency | 540 ms | 630 ms | 9,773 ms |
| Failed jobs | 0 | 0 | 0 |
| Remaining backlog | 0 | 0 | 0 |

Latency measures database receipt to processing completion, including queue waiting time.

Across the three benchmark scenarios, 10,030 additional events were accepted and processed. At the end of benchmarking, the database contained 17,547 completed processing jobs.

Normal and high workloads achieved sub-second P95 processing latency. Burst workloads demonstrated eventual processing completion with increased queue latency.

The highest observed average throughput was 108.24 events per second. The nominal 200 EPS burst rate was not sustained.

These results represent a local development environment, not production capacity guarantees.

## Failure Recovery Validation

| Scenario | Observed result |
|---|---|
| API interruption | Service recovered |
| Event worker interruption | Durable backlog drained |
| Abrupt worker exit after claiming job | Lease recovery and successful retry |
| PostgreSQL restart | 6,293 existing event/job counts preserved |
| Active processing after database restart | Event and notification completed |
| Simulator restart during API outage | 479/479 captured valid events recovered |
| Duplicate telemetry | Duplicate ingestion prevented |
| Malformed telemetry | Invalid records rejected |
| Notification failure | Retry and terminal failure handling verified |
| Fresh database initialisation | Seven tables and three default rules created |

Persistence verification used record counts, selected records and captured event identifiers rather than complete database checksums.

## Running Tests

Install backend dependencies in a Python virtual environment:

```bash
pip install -r backend/requirements.txt
```

Ensure the test database configuration is available through `.env`.

Run the test suite:

```bash
python -m pytest tests -q
```

Build the frontend:

```bash
cd frontend
npm ci
npm run build
```

## Repository Structure

```text
OpsPulse/
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── schemas/
│   │   ├── services/
│   │   └── workers/
│   └── requirements.txt
├── database/
│   ├── migrations/
│   ├── queries/
│   └── seed.sql
├── frontend/
├── simulator/
├── tests/
├── scripts/
├── docs/
│   └── adr/
├── compose.yaml
├── Dockerfile
├── .env.example
└── README.md
```

## Engineering Trade-offs

PostgreSQL was selected as both the application database and durable processing queue to reduce infrastructure complexity and support transactional consistency.

SSE was selected over WebSockets because operational updates primarily flow from the server to the dashboard.

A modular backend with separate worker processes was selected instead of distributed microservices to simplify deployment while preserving independent processing responsibilities.

These choices favour operational simplicity for the assignment's scope while providing clear paths for future scaling.

## Known Limitations and Future Improvements

- Authentication, authorisation and multi-tenancy are not implemented.
- Notification delivery uses a simulated provider.
- Individual simulated device outages stop telemetry generation; persistent buffering models transport unavailability.
- SSE uses state-change polling rather than a durable replayable event stream.
- Rule evaluation uses the configuration available at processing time.
- Existing database volumes require explicit migration management for future schema changes.
- Burst latency could be improved through concurrent workers, batch database operations and profiling.
- Production deployment would require TLS, secret management, monitoring, backups and resource limits.
- Fresh database initialisation was verified; a complete clean-machine deployment remains an additional validation step.

## Author

Rahul Sunda  
Indian Institute of Technology Bombay  
Forward Deployed Engineer Technical Assignment