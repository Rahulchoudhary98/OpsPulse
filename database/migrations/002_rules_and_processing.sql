
BEGIN;

-- =========================================
-- TABLE 3: CONFIGURABLE RULES
-- =========================================

CREATE TABLE rules (
    rule_id UUID PRIMARY KEY
        DEFAULT gen_random_uuid(),

    name VARCHAR(150) NOT NULL,

    description TEXT,

    rule_type VARCHAR(30) NOT NULL,

    device_type VARCHAR(50),

    device_id UUID
        REFERENCES devices(device_id)
        ON DELETE RESTRICT,

    severity VARCHAR(20) NOT NULL
        DEFAULT 'warning',

    configuration JSONB NOT NULL,

    enabled BOOLEAN NOT NULL
        DEFAULT TRUE,

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    updated_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    CONSTRAINT valid_rule_type
        CHECK (
            rule_type IN (
                'threshold',
                'event_type',
                'missing_reporting'
            )
        ),

    CONSTRAINT valid_rule_severity
        CHECK (
            severity IN (
                'info',
                'warning',
                'critical'
            )
        ),

    CONSTRAINT valid_rule_configuration
        CHECK (
            jsonb_typeof(configuration) = 'object'
        ),

    CONSTRAINT valid_rule_name
        CHECK (LENGTH(TRIM(name)) > 0)
);


-- =========================================
-- TABLE 4: DURABLE PROCESSING JOBS
-- =========================================

CREATE TABLE processing_jobs (
    job_id UUID PRIMARY KEY
        DEFAULT gen_random_uuid(),

    event_id UUID NOT NULL UNIQUE,

    status VARCHAR(20) NOT NULL
        DEFAULT 'pending',

    attempts INTEGER NOT NULL
        DEFAULT 0,

    max_attempts INTEGER NOT NULL
        DEFAULT 5,

    available_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    locked_by VARCHAR(150),

    claim_token UUID,

    locked_at TIMESTAMPTZ,

    lease_expires_at TIMESTAMPTZ,

    last_error TEXT,

    completed_at TIMESTAMPTZ,

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    updated_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    CONSTRAINT fk_processing_event
        FOREIGN KEY (event_id)
        REFERENCES events(event_id)
        ON DELETE RESTRICT,

    CONSTRAINT valid_job_status
        CHECK (
            status IN (
                'pending',
                'processing',
                'completed',
                'failed'
            )
        ),

    CONSTRAINT valid_job_attempts
        CHECK (
            attempts >= 0
            AND max_attempts > 0
            AND attempts <= max_attempts
        ),

    CONSTRAINT valid_job_lock
        CHECK (
            (
                status = 'processing'
                AND locked_by IS NOT NULL
                AND claim_token IS NOT NULL
                AND locked_at IS NOT NULL
                AND lease_expires_at IS NOT NULL
                AND lease_expires_at > locked_at
            )
            OR
            (
                status <> 'processing'
                AND locked_by IS NULL
                AND claim_token IS NULL
                AND locked_at IS NULL
                AND lease_expires_at IS NULL
            )
        ),

    CONSTRAINT valid_job_completion
        CHECK (
            (status = 'completed')
            = (completed_at IS NOT NULL)
        )
);


-- =========================================
-- INDEXES
-- =========================================

CREATE INDEX idx_rules_enabled_type
ON rules (rule_type)
WHERE enabled = TRUE;

CREATE INDEX idx_rules_device
ON rules (device_id)
WHERE device_id IS NOT NULL;

CREATE INDEX idx_jobs_pending
ON processing_jobs (available_at, created_at)
WHERE status = 'pending';

CREATE INDEX idx_jobs_expired_leases
ON processing_jobs (lease_expires_at)
WHERE status = 'processing';

CREATE INDEX idx_jobs_status
ON processing_jobs (status);


-- =========================================
-- BACKFILL EXISTING EVENTS
-- =========================================

INSERT INTO processing_jobs (event_id)
SELECT event_id
FROM events
ON CONFLICT (event_id) DO NOTHING;

COMMIT;
