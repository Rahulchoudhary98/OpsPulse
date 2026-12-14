UPDATE processing_jobs
SET
    status = CASE
        WHEN attempts >= max_attempts
            THEN 'failed'
        ELSE 'pending'
    END,

    available_at = NOW(),

    locked_by = NULL,
    claim_token = NULL,
    locked_at = NULL,
    lease_expires_at = NULL,

    last_error = 'Worker lease expired',

    updated_at = NOW()

WHERE status = 'processing'
  AND lease_expires_at <= NOW()

RETURNING
    job_id,
    status,
    attempts,
    last_error;