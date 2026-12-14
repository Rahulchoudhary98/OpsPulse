BEGIN;

INSERT INTO rules (
    name,
    description,
    rule_type,
    device_type,
    severity,
    configuration
)
SELECT
    'High Temperature Alert',
    'Detect temperatures above 80 degrees Celsius.',
    'threshold',
    'temperature_sensor',
    'critical',
    '{
        "event_type": "temperature_reading",
        "field": "temperature",
        "operator": "gt",
        "threshold": 80
    }'::jsonb
WHERE NOT EXISTS (
    SELECT 1
    FROM rules
    WHERE name = 'High Temperature Alert'
);


INSERT INTO rules (
    name,
    description,
    rule_type,
    severity,
    configuration
)
SELECT
    'Motor Failure Alert',
    'Detect industrial motor failure events.',
    'event_type',
    'critical',
    '{"event_type": "motor_failure"}'::jsonb
WHERE NOT EXISTS (
    SELECT 1
    FROM rules
    WHERE name = 'Motor Failure Alert'
);


INSERT INTO rules (
    name,
    description,
    rule_type,
    severity,
    configuration
)
SELECT
    'Device Offline Alert',
    'Detect devices that have stopped reporting.',
    'missing_reporting',
    'warning',
    '{"timeout_seconds": 120}'::jsonb
WHERE NOT EXISTS (
    SELECT 1
    FROM rules
    WHERE name = 'Device Offline Alert'
);

COMMIT;