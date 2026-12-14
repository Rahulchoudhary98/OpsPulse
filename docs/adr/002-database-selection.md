# ADR-002: PostgreSQL as the Primary Database

Status: Accepted

## Context

OpsPulse requires durable event storage, flexible event payloads, relational integrity, transactional consistency and safe concurrent background processing.

## Alternatives Considered

- PostgreSQL
- MongoDB
- SQLite

## Decision

Use PostgreSQL 16 as the primary system database. Use relational tables for operational entities and JSONB columns for flexible event payloads and rule configuration.

Use SQLite only for persistent local buffering within the device simulator.

## Rationale

PostgreSQL supports ACID transactions, foreign keys, unique constraints, JSONB indexing, partial indexes and row-level locking.

These capabilities allow event ingestion, processing job creation, incident deduplication and notification persistence to be implemented using database-enforced guarantees.

## Trade-offs

PostgreSQL requires a running database service and schema migrations. A PostgreSQL-backed processing queue may introduce contention at significantly higher workloads.

## Future Evolution

If measured workloads exceed the practical limits of the database-backed queue, evaluate dedicated messaging infrastructure such as RabbitMQ or Kafka.

Such infrastructure will not be introduced prematurely into the initial prototype.