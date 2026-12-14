BEGIN;

-- =========================================
-- TABLE 1: DEVICES
-- =========================================

CREATE TABLE devices (
    device_id UUID PRIMARY KEY
        DEFAULT gen_random_uuid(),

    name VARCHAR(100) NOT NULL,

    device_type VARCHAR(50) NOT NULL,

    location TEXT,

    status VARCHAR(20) NOT NULL
        DEFAULT 'unknown',

    last_seen_at TIMESTAMPTZ,

    last_event_at TIMESTAMPTZ,

    metadata JSONB NOT NULL
        DEFAULT '{}'::jsonb,

    created_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    updated_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    CONSTRAINT valid_device_status
        CHECK (
            status IN (
                'online',
                'offline',
                'unknown'
            )
        ),

    CONSTRAINT valid_device_metadata
        CHECK (
            jsonb_typeof(metadata) = 'object'
        )
);


-- =========================================
-- TABLE 2: EVENTS
-- =========================================

CREATE TABLE events (
    event_id UUID PRIMARY KEY,

    device_id UUID NOT NULL,

    event_type VARCHAR(100) NOT NULL,

    occurred_at TIMESTAMPTZ NOT NULL,

    received_at TIMESTAMPTZ NOT NULL
        DEFAULT NOW(),

    payload JSONB NOT NULL
        DEFAULT '{}'::jsonb,

    schema_version INTEGER NOT NULL
        DEFAULT 1,

    CONSTRAINT fk_events_device
        FOREIGN KEY (device_id)
        REFERENCES devices(device_id)
        ON DELETE RESTRICT,

    CONSTRAINT valid_event_type
        CHECK (LENGTH(TRIM(event_type)) > 0),

    CONSTRAINT valid_event_payload
        CHECK (
            jsonb_typeof(payload) = 'object'
        ),

    CONSTRAINT valid_schema_version
        CHECK (schema_version >= 1)
);


-- =========================================
-- INDEXES
-- =========================================

CREATE INDEX idx_devices_status_last_seen
ON devices (status, last_seen_at);

CREATE INDEX idx_events_device_occurred
ON events (device_id, occurred_at DESC);

CREATE INDEX idx_events_received_at
ON events (received_at DESC);

CREATE INDEX idx_events_type_occurred
ON events (event_type, occurred_at DESC);

COMMIT;