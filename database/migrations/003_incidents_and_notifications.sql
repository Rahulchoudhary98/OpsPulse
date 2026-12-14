
BEGIN;

-- =========================================
-- TABLE 5: INCIDENTS
-- =========================================

CREATE TABLE incidents (
    incident_id UUID PRIMARY KEY
        DEFAULT gen_random_uuid(),

    device_id UUID NOT NULL
        REFERENCES devices(device_id)
        ON DELETE RESTRICT,

    rule_id UUID NOT NULL
        REFERENCES rules(rule_id)
        ON DELETE RESTRICT,

    title VARCHAR(200) NOT NULL,

    severity VARCHAR(20) NOT NULL,

    status VARCHAR(20) NOT NULL
        DEFAULT 'open',

    first_detected_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    last_detected_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    occurrence_count INTEGER NOT NULL
        DEFAULT 1,

    rule_snapshot JSONB NOT NULL,

    evidence JSONB NOT NULL
        DEFAULT '{}'::jsonb,

    acknowledged_at TIMESTAMPTZ,

    acknowledged_by VARCHAR(150),

    resolved_at TIMESTAMPTZ,

    resolved_by VARCHAR(150),

    resolution_note TEXT,

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    updated_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    CONSTRAINT valid_incident_status
        CHECK (
            status IN (
                'open',
                'acknowledged',
                'resolved'
            )
        ),

    CONSTRAINT valid_incident_severity
        CHECK (
            severity IN (
                'info',
                'warning',
                'critical'
            )
        ),

    CONSTRAINT valid_occurrence_count
        CHECK (occurrence_count >= 1),

    CONSTRAINT valid_detection_times
        CHECK (
            last_detected_at >= first_detected_at
        ),

    CONSTRAINT valid_rule_snapshot
        CHECK (
            jsonb_typeof(rule_snapshot) = 'object'
        ),

    CONSTRAINT valid_incident_evidence
        CHECK (
            jsonb_typeof(evidence) = 'object'
        ),

    CONSTRAINT valid_acknowledgement
        CHECK (
            (acknowledged_at IS NULL)
            = (acknowledged_by IS NULL)
        ),

    CONSTRAINT valid_acknowledged_status
        CHECK (
            status <> 'acknowledged'
            OR acknowledged_at IS NOT NULL
        ),

    CONSTRAINT valid_open_status
        CHECK (
            status <> 'open'
            OR acknowledged_at IS NULL
        ),

    CONSTRAINT valid_resolution
        CHECK (
            (
                status = 'resolved'
                AND resolved_at IS NOT NULL
                AND resolved_by IS NOT NULL
            )
            OR
            (
                status <> 'resolved'
                AND resolved_at IS NULL
                AND resolved_by IS NULL
            )
        )
);


-- =========================================
-- TABLE 6: INCIDENT EVENT EVIDENCE
-- =========================================

CREATE TABLE incident_events (
    incident_id UUID NOT NULL
        REFERENCES incidents(incident_id)
        ON DELETE RESTRICT,

    event_id UUID NOT NULL
        REFERENCES events(event_id)
        ON DELETE RESTRICT,

    evaluation_details JSONB NOT NULL
        DEFAULT '{}'::jsonb,

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    PRIMARY KEY (incident_id, event_id),

    CONSTRAINT valid_evaluation_details
        CHECK (
            jsonb_typeof(evaluation_details)
            = 'object'
        )
);


-- =========================================
-- TABLE 7: NOTIFICATION OUTBOX
-- =========================================

CREATE TABLE notification_outbox (
    notification_id UUID PRIMARY KEY
        DEFAULT gen_random_uuid(),

    incident_id UUID NOT NULL
        REFERENCES incidents(incident_id)
        ON DELETE RESTRICT,

    notification_type VARCHAR(50) NOT NULL
        DEFAULT 'incident_created',

    channel VARCHAR(50) NOT NULL
        DEFAULT 'simulated',

    payload JSONB NOT NULL,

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

    sent_at TIMESTAMPTZ,

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    updated_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    CONSTRAINT uq_incident_notification
        UNIQUE (
            incident_id,
            notification_type,
            channel
        ),

    CONSTRAINT valid_notification_status
        CHECK (
            status IN (
                'pending',
                'processing',
                'sent',
                'failed'
            )
        ),

    CONSTRAINT valid_notification_attempts
        CHECK (
            attempts >= 0
            AND max_attempts > 0
            AND attempts <= max_attempts
        ),

    CONSTRAINT valid_notification_payload
        CHECK (
            jsonb_typeof(payload) = 'object'
        ),

    CONSTRAINT valid_notification_sent
        CHECK (
            (status = 'sent')
            = (sent_at IS NOT NULL)
        ),

    CONSTRAINT valid_notification_lock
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
        )
);


-- =========================================
-- INCIDENT INDEXES
-- =========================================

CREATE UNIQUE INDEX uq_active_incident_device_rule
ON incidents (device_id, rule_id)
WHERE status IN ('open', 'acknowledged');

CREATE INDEX idx_incidents_status_severity
ON incidents (status, severity);

CREATE INDEX idx_incidents_device_created
ON incidents (device_id, created_at DESC);

CREATE INDEX idx_incidents_created
ON incidents (created_at DESC);

CREATE INDEX idx_incidents_rule
ON incidents (rule_id);


-- =========================================
-- EVIDENCE INDEXES
-- =========================================

CREATE INDEX idx_incident_events_event
ON incident_events (event_id);


-- =========================================
-- NOTIFICATION INDEXES
-- =========================================

CREATE INDEX idx_notifications_pending
ON notification_outbox (available_at, created_at)
WHERE status = 'pending';

CREATE INDEX idx_notifications_expired_leases
ON notification_outbox (lease_expires_at)
WHERE status = 'processing';

CREATE INDEX idx_notifications_status
ON notification_outbox (status);

COMMIT;
