# ADR-008: Containerized Deployment

## Status

Accepted

## Context

OpsPulse consists of a FastAPI backend, PostgreSQL,
three background workers, a React dashboard and a
device simulator.

Running each component manually increases deployment
complexity and introduces environment inconsistencies.

## Decision

Use Docker Compose for single-host deployment.

Use a shared Python image for the API, background
workers and simulator.

Use a multi-stage frontend image with Node.js for
compilation and Nginx for production serving.

Use PostgreSQL and SQLite persistent volumes.

Use Nginx as a same-origin reverse proxy for REST
APIs and Server-Sent Events.

## Alternatives Considered

### Manual process deployment

Advantages:
- Simple local debugging.
- No container build overhead.

Disadvantages:
- Multiple manually managed processes.
- Environment inconsistencies.
- More difficult reproduction.

### Kubernetes

Advantages:
- Advanced orchestration.
- Horizontal scaling.
- Automated service management.

Disadvantages:
- Excessive complexity for the assignment.
- Higher operational overhead.

## Consequences

Positive:
- Reproducible deployment.
- Consistent runtime dependencies.
- Persistent database storage.
- Independent service restart policies.
- Simplified service networking.

Negative:
- Additional image storage.
- Single-host deployment limitations.
- No automatic schema upgrade mechanism.
- No high-availability guarantees.

## Reliability

PostgreSQL retains committed events and processing jobs.

Workers recover expired processing leases.

The simulator retains unacknowledged events in SQLite.

Nginx response buffering is disabled for SSE.

API readiness checks verify database connectivity.

## Limitations

This deployment targets a local demonstration and
single-host evaluation.

Production deployment would require authentication,
TLS, secret management, backups, migration tooling,
resource limits and external monitoring.

Docker health checks expose unhealthy status but do
not independently restart an unhealthy running process.