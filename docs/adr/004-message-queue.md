# ADR-004: PostgreSQL-Backed Durable Processing Queue

## Status

Accepted

## Context

Device events must be processed asynchronously while remaining recoverable during application crashes, worker failures and sudden increases in ingestion volume.

## Alternatives Considered

- Synchronous request processing
- PostgreSQL-backed processing queue
- Redis with Celery
- RabbitMQ
- Apache Kafka

## Decision

Use a PostgreSQL-backed durable processing queue with independent background workers.

Persist incoming events and their corresponding processing jobs within the same database transaction.

Use row-level locking and FOR UPDATE SKIP LOCKED for concurrent job claiming.

Use processing leases, claim tokens, bounded retries and delayed retry scheduling to recover failed or abandoned jobs.

## Rationale

- Avoids introducing additional infrastructure.
- Eliminates the event-to-queue dual-write problem.
- Supports durable processing and transactional consistency.
- Provides inspectable processing state and backlog metrics.
- Fits the implementation timeline and prototype workload.

## Trade-offs

- Polling introduces processing latency and database overhead.
- High-volume workloads may create database contention.
- Queue cleanup and retry management must be implemented explicitly.

## Delivery Semantics

At-least-once processing with idempotent side effects.

## Future Evolution

Evaluate dedicated messaging infrastructure if measured throughput, processing latency or database contention exceeds acceptable limits.