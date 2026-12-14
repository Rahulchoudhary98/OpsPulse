# OpsPulse — Reliability Engineering

## Event Ingestion

Incoming events use stable device-generated UUIDs. PostgreSQL primary key constraints prevent duplicate event storage.

Event persistence and processing job creation must occur within a single database transaction.

## Concurrent Processing

Workers claim eligible jobs using row-level locking and FOR UPDATE SKIP LOCKED.

Each claim establishes a unique ownership token and a time-limited processing lease.

## Worker Failure Recovery

Expired processing leases are detected by a recovery mechanism.

Abandoned jobs return to the pending state when retry attempts remain. Jobs that exhaust their retry budget enter the failed state.

## Stale Worker Protection

Workers must validate their claim token and lease before committing processing effects.

Incident creation, evidence insertion, notification outbox insertion and successful job completion must occur atomically.

## Retry Policy

Initial proposed configuration:

- Maximum processing attempts: 5
- Processing lease: 30 seconds
- Base retry delay: 2 seconds
- Maximum retry delay: 60 seconds
- Retry strategy: exponential backoff with jitter

## Delivery Semantics

OpsPulse uses at-least-once processing with idempotent side effects.

Exactly-once delivery across external systems is not assumed.

## Known Limitations

The PostgreSQL-backed queue introduces polling overhead and may require cleanup, partitioning or dedicated messaging infrastructure at higher workloads.

Long-running processing operations may require lease renewal.

Database-level mechanisms are tested independently before integration with the application worker.

## Worker Ownership and Retry Management

OpsPulse uses a PostgreSQL-backed durable processing queue with at-least-once processing semantics.

Workers claim available jobs using row-level locking and `FOR UPDATE SKIP LOCKED`. Each processing attempt receives a unique claim token and a time-limited lease.

### Worker Fencing

Before committing incident-related changes, the worker must verify its ownership using the job ID, worker ID, claim token and lease expiry.

Stale workers are prevented from committing database changes after losing ownership.

### Transactional Processing

Incident creation, incident evidence persistence, notification outbox insertion and job completion must occur within the same database transaction.

A failure in any operation causes the complete transaction to roll back.

### Retry Strategy

Temporary processing failures are handled using bounded exponential backoff with randomized jitter.

The default configuration is:

- Maximum processing attempts: 5
- Initial retry delay: 2 seconds
- Maximum retry delay: 60 seconds
- Worker lease duration: 30 seconds
- Queue polling interval: 0.5 seconds

### Crash Recovery

Expired processing leases are periodically recovered in batches of up to 100 jobs. Jobs with remaining attempts return to the pending state, while exhausted jobs transition to the failed state.

### Trade-offs and Limitations

The PostgreSQL-backed queue reduces infrastructure complexity compared with introducing a dedicated message broker.

However, high-volume workloads may introduce database contention and require dedicated queue infrastructure.

The initial implementation assumes short processing tasks that finish within the configured lease duration. Long-running tasks may require lease renewal or heartbeat mechanisms.

Exactly-once execution is not guaranteed. Idempotent database operations and transactional processing are used to prevent duplicate persistent effects.

Database concurrency and crash-recovery behavior must be verified through integration testing.

## Missing-Reporting Detection

OpsPulse uses an independent periodic monitoring worker to detect devices that have stopped reporting telemetry.

The monitoring worker evaluates enabled missing-reporting rules every 10 seconds by default.

### Time Semantics

Device connectivity is evaluated using server-side last_seen_at timestamps rather than device-generated event occurrence timestamps.

Devices that have never reported are evaluated using their registration timestamps.

### Concurrency Control

The monitoring worker acquires a device-level row lock before evaluating reporting status. The ingestion service uses the same locking mechanism to serialize concurrent connectivity updates.

Each device is evaluated within an independent database transaction.

### Offline Incident Deduplication

A continuous reporting outage produces one active incident per device and missing-reporting rule.

Repeated monitoring checks refresh incident evidence without increasing the occurrence count or creating additional notifications.

Previously resolved incidents are not reopened during the same reporting outage.

### Recovery Behavior

New accepted telemetry updates device connectivity to online.

Incident resolution remains an explicit operator action.

### Evidence Persistence

Missing-reporting incidents preserve reporting timestamps, timeout configuration, elapsed duration and evaluation details directly in the incident evidence field.

Synthetic telemetry events are not generated for missing-reporting conditions.

### Limitations

The initial implementation periodically scans registered devices and evaluates applicable rules individually.

Larger deployments may require indexed deadline scheduling, batched rule evaluation or partitioned monitoring workers.

Detection latency depends on the monitoring interval, database performance and fleet size.

Multiple outages occurring before an active incident is resolved are represented by the same incident rather than separate occurrence records.


## Notification Delivery and Failure Recovery

### Architecture

OpsPulse uses a transactional outbox to decouple incident generation from notification delivery.

Incident creation and notification enqueueing occur within the same database transaction. A separate notification worker asynchronously claims and delivers pending notifications.

This prevents temporary notification-provider failures from blocking event processing or incident generation.

### Reliability Mechanisms

- Durable notification storage in PostgreSQL.
- Concurrent worker coordination using `FOR UPDATE SKIP LOCKED`.
- Lease-based ownership with unique claim tokens.
- Recovery of expired processing leases.
- Exponential backoff with randomized jitter.
- Maximum of five delivery attempts by default.
- Persistent error information for troubleshooting.
- Terminal failed state for exhausted or permanent failures.
- Unique notification constraints to prevent duplicate enqueueing.
- Stable notification identifiers for downstream idempotency.

### Manual Reliability Validation

Validation performed on December 14, 2026.

| Scenario | Observed result |
|---|---|
| Normal delivery | Five notifications delivered on their first attempt |
| Temporary provider failure | Notification returned to pending state |
| Retry scheduling | Retry delay of approximately 1.99 seconds |
| Retry exhaustion | Notification transitioned to failed after five attempts |
| Worker restart and provider recovery | Notification successfully delivered on its second attempt |
| Error clearance | Previous error cleared after successful delivery |
| Queue consistency | Six sent, two intentionally failed, zero pending |

The controlled recovery experiment demonstrated that a notification remained durably stored across worker downtime and was successfully delivered after normal operation resumed.

### Operational Learning

An initial recovery experiment was affected by two independent notification workers running with different failure-injection configurations against the same database queue.

The issue was identified through process inspection and worker logs. The conflicting worker was stopped, and the experiment was repeated using a controlled single-attempt execution.

This highlights the importance of consistent runtime configuration and isolated failure-injection environments.

### Delivery Guarantees and Limitations

OpsPulse provides durable notification enqueueing, bounded retries and at-least-once delivery attempts.

Exactly-once external delivery is not guaranteed. A worker may successfully deliver a notification but crash before recording the successful delivery in PostgreSQL.

Stable notification identifiers are available for downstream idempotency. A production notification provider should support idempotency keys or equivalent deduplication mechanisms.

The current notification provider is simulated. Actual email, SMS or webhook delivery is outside the current implementation scope.

Failed notifications are retained for inspection. An administrative replay mechanism can be introduced as a future enhancement.