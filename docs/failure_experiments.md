## REL-01: API Outage and Reverse Proxy Recovery

### Objective

Validate system recovery following API unavailability and Docker container network address reassignment.

### Failure Injection

The FastAPI container was stopped and subsequently restarted while PostgreSQL, Nginx, processing workers and the device simulator remained operational.

### Observed Failure

Following API recovery, direct requests to FastAPI returned successful readiness responses, but requests through Nginx returned HTTP 502 Bad Gateway.

### Root Cause Analysis

Docker reassigned the API container's IP address from 172.21.0.4 to 172.21.0.8. The simulator subsequently occupied the previous API address.

Nginx retained its initially resolved upstream address, causing requests to be routed to the incorrect container.

Docker inspection and DNS lookup confirmed the address reassignment.

### Corrective Action

Implemented dynamic upstream DNS resolution using:

- Docker embedded DNS resolver at 127.0.0.11.
- Five-second DNS cache validity.
- Shared upstream memory zone.
- Dynamic upstream hostname resolution.

Only the frontend image was rebuilt and redeployed. Backend services and persistent database volumes were preserved.

### Regression Test

The API container was stopped for 30 seconds and restarted. After a 15-second waiting period, readiness through Nginx returned a successful response without manually restarting the reverse proxy.

The simulator buffer contained zero outstanding events following recovery.

### Results

- Nginx configuration validation: Passed.
- Reverse proxy recovery: Passed.
- REST API connectivity: Passed.
- SSE streaming after configuration change: Passed.
- Simulator backlog after recovery: Zero.
- Persisted events at post-fix snapshot: 4,294.
- Completed processing jobs at post-fix snapshot: 4,294.
- Failed processing jobs at post-fix snapshot: Zero.

### Remaining Validation

Capture simulator backlog growth during an outage, verify persistence across simulator restart, test browser reconnection without manual refresh, and validate dynamic DNS recovery following forced API container recreation.


## REL-02: Event Worker Interruption and Durable Queue Recovery

### Objective

Validate that telemetry ingestion remains operational during event worker unavailability and that persisted processing jobs are recovered after worker restoration.

### Failure Injection

The event-worker container was stopped for 60 seconds while the API, PostgreSQL, simulator, frontend and other workers remained operational.

### Observations

- Initial completed processing jobs: 5,163.
- Completed jobs during the outage: 5,208.
- Pending jobs after the initial 60-second outage: 291.
- Maximum observed pending jobs before restoration: 402.
- API readiness remained successful.
- Simulator continued transmitting telemetry.
- Approximate observed ingestion rate: 4.85 events per second.

### Recovery

The event worker was restarted. The accumulated backlog was fully processed by the first post-recovery queue inspection.

### Final Consistency Verification

- Persisted events: 5,898.
- Processing jobs: 5,898.
- Completed jobs: 5,898.
- Pending jobs: 0.
- Failed jobs: 0.
- Orphan events: 0.
- Duplicate active incidents: 0.

### Conclusion

The experiment validates the separation of ingestion and asynchronous processing using a durable PostgreSQL-backed queue.

Temporary worker unavailability did not prevent telemetry ingestion. Persisted jobs were successfully processed following worker restoration.

### Limitations

This experiment used a graceful container stop. Abrupt process termination and recovery of an in-flight job require a separate experiment. Exact backlog recovery latency was not instrumented.


## REL-03: Abrupt Worker Termination and Expired Lease Recovery

### Objective

Validate recovery of an abandoned processing job following abrupt worker termination after a committed job claim.

### Failure Injection

The device simulator and regular event worker were stopped. A controlled temperature reading of 105.5°C was submitted through the ingestion API.

A temporary worker container claimed the persisted job using the production claim_job implementation and immediately terminated using os._exit(137), bypassing normal Python cleanup.

### Observations

- Test event ID: e40b023b-6e16-4edf-ae12-6b3c544f5c11
- Processing job ID: f37b99ed-a7ef-4896-989c-3135c11ef0e6
- Initial processing attempts: 0
- Attempts following first claim: 1
- Configured lease duration: 30 seconds
- Abandoned job remained persisted in the processing state.
- Lease expiration was verified directly in PostgreSQL.

### Recovery

The regular event worker was restarted after lease expiration.

The recovery mechanism identified the abandoned job, returned it to the pending state and reclaimed it under a new worker identity.

The job successfully completed on its second processing attempt.

### Results

- Recovered abandoned jobs: 1/1
- Final job status: completed
- Final processing attempts: 2
- Recovered event processing duration: 13.27 ms
- Worker readiness to job completion: approximately 24.25 ms
- Incident evidence records for the test event: 1
- Total completed processing jobs: 6,293
- Pending jobs: 0
- Processing jobs: 0
- Failed jobs: 0

### Conclusion

The experiment validates durable job ownership, lease expiration, automatic job recovery and successful retry following abrupt process termination.

The recovered event contributed exactly one evidence record to its matching incident.

### Limitations

The controlled failure occurred after job claiming but before event processing. Other failure points, including interruption during transaction execution, require separate validation.

The observed overall recovery duration includes intentional waiting periods and is not representative of normal event processing latency.

## REL-09: PostgreSQL Outage, Persistence and Service Recovery

### Objective

Validate persistent data retention and automatic recovery of dependent application services following temporary PostgreSQL unavailability.

### Failure Injection

The PostgreSQL container was stopped while the API, event worker, offline worker, notification worker and frontend remained operational.

The simulator was stopped to maintain a controlled workload.

### Observed Behaviour During Outage

- API readiness correctly reported database unavailability.
- Workers encountered database connection pool timeouts.
- Docker DNS temporarily failed to resolve the stopped PostgreSQL service.
- Workers remained operational and continued retrying database operations.

### Recovery

PostgreSQL was restarted without manually restarting the API or dependent workers.

Docker DNS resolution recovered, new database connections were successfully established, and API readiness returned a successful response.

The offline monitoring worker resumed checking all registered devices without errors.

### Persistence Verification

Before database restart:

- Persisted events: 6,293
- Completed processing jobs: 6,293

After database restart:

- Persisted events: 6,293
- Completed processing jobs: 6,293

The previous crash-recovery test job retained its completed status and two processing attempts.

### Active Pipeline Recovery

A dedicated temperature sensor was registered after database recovery.

A controlled temperature reading of 110.5°C was submitted through the ingestion API.

The event worker processed the event successfully on its first attempt, generated a critical high-temperature incident, and created a notification outbox entry.

The notification worker successfully delivered the simulated notification on its first attempt.

Observed processing-completion-to-notification-sent latency: 376.70 ms.

### Final Results

- Persisted events: 6,294
- Completed processing jobs: 6,294
- Processing completion rate: 100%
- Previously persisted event count retained: 100%
- Manual dependent-service restarts required: 0

### Conclusion

The experiment validates automatic database reconnection, persistence across PostgreSQL restart, and active recovery of the asynchronous event processing and notification pipeline.

### Limitations

The experiment validates container restart