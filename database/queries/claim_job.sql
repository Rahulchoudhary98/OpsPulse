WITH next_job AS (
    SELECT job_id
    FROM processing_jobs
    WHERE status = 'pending'
      AND available_at <= NOW()
      AND attempts < max_attempts
    ORDER BY available_at, created_at, job_id
    FOR UPDATE SKIP LOCKED
    LIMIT 1
)
UPDATE processing_jobs AS job
SET
    status = 'processing',
    attempts = job.attempts + 1,
    locked_by = 'worker-01',
    claim_token = gen_random_uuid(),
    locked_at = NOW(),
    lease_expires_at = NOW() + INTERVAL '30 seconds',
    updated_at = NOW()
FROM next_job
WHERE job.job_id = next_job.job_id
RETURNING job.*;