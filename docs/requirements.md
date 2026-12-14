# OpsPulse — System Requirements

## Functional Requirements

| ID | Requirement |
|---|---|
| FR-01 | Maintain unique device identities and connectivity status. |
| FR-02 | Accept individual and batched device events. |
| FR-03 | Validate incoming events and report malformed records. |
| FR-04 | Deduplicate events using stable event identifiers. |
| FR-05 | Preserve delayed and out-of-order events without corrupting current device state. |
| FR-06 | Persist accepted events and processing jobs atomically. |
| FR-07 | Support configurable threshold-based rules. |
| FR-08 | Support configurable event-type rules. |
| FR-09 | Detect devices that stop reporting. |
| FR-10 | Generate incidents with associated evidence. |
| FR-11 | Prevent duplicate active incidents for the same device and rule. |
| FR-12 | Support incident acknowledgement and resolution. |
| FR-13 | Display live device status, events, incidents and statistics. |
| FR-14 | Recover dashboard state after connection interruptions. |
| FR-15 | Deliver notifications with persistent retry handling. |
| FR-16 | Simulate device disconnection, offline buffering and replay. |
| FR-17 | Expose health checks, structured logs and processing status. |
| FR-18 | Provide inspectable rule evaluation and incident evidence. |

## Non-Functional Requirements

| ID | Requirement |
|---|---|
| NFR-01 | Accepted events must survive application process restarts. |
| NFR-02 | Repeated event delivery must not produce duplicate effects. |
| NFR-03 | Concurrent workers must safely claim processing jobs. |
| NFR-04 | Failed processing jobs must be recoverable. |
| NFR-05 | Notification failures must not block event processing. |
| NFR-06 | The system must support reproducible local deployment. |
| NFR-07 | Configuration and credentials must be externalized. |
| NFR-08 | Important failure scenarios must have automated tests. |

## Proposed Performance Targets

These are prototype engineering targets, not measured results or client-specified guarantees.

- Simulated devices: 100
- Normal ingestion: 20 events per second
- Burst ingestion: 200 events per second
- Target dashboard update latency: less than 2 seconds under normal load

Actual performance will be measured during integration and load testing.

## Delivery Semantics

The system uses at-least-once delivery with idempotent processing rather than claiming exactly-once delivery across distributed components.