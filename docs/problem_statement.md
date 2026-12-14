# OpsPulse — Structured Problem Statement

## Background

Distributed devices continuously generate operational events while operating under unreliable network conditions. Devices may disconnect, transmit duplicate events, report events out of order, or reconnect with large volumes of buffered data.

## Problem

Build a centralized real-time operations platform that reliably converts device-generated events into actionable operational incidents while maintaining data consistency during network interruptions, application restarts and processing failures.

## Objectives

- Reliably ingest and persist device events.
- Handle duplicate, malformed and out-of-order events.
- Monitor device connectivity and availability.
- Evaluate configurable operational rules.
- Generate actionable and deduplicated incidents.
- Provide real-time operational visibility.
- Deliver notifications with failure recovery.
- Maintain system observability and explainability.

## Engineering Constraints

- Unreliable device connectivity.
- Duplicate event delivery.
- Unpredictable event arrival order.
- Sudden increases in event volume.
- Potential worker and notification failures.
- Limited implementation time of approximately 8–12 hours.

## Proposed Solution

An event-driven modular monolith using FastAPI, PostgreSQL, asynchronous processing workers, a persistent device simulator and a React-based real-time dashboard.

## Design Priorities

1. Correctness
2. Reliability
3. Simplicity
4. Maintainability
5. Observability
6. Extensibility

## Out of Scope for the Initial Prototype

Physical hardware integration, Kubernetes orchestration, advanced predictive analytics, multi-tenancy and comprehensive enterprise authentication.

## Success Criteria

The platform must demonstrate reliable event ingestion, configurable rule evaluation, incident lifecycle management, offline buffering and replay, real-time dashboard synchronization and recovery from representative failure scenarios.