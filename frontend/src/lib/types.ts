
export interface Device {
  device_id: string
  name: string
  device_type: string
  location: string | null
  status: 'online' | 'offline' | 'unknown'
  last_seen_at: string | null
  last_event_at: string | null
  metadata: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface TelemetryEvent {
  event_id: string
  device_id: string
  event_type: string
  occurred_at: string
  received_at: string
  payload: Record<string, unknown>
  schema_version: number
}

export interface Incident {
  incident_id: string
  device_id: string
  rule_id: string
  title: string
  severity: 'info' | 'warning' | 'critical'
  status: 'open' | 'acknowledged' | 'resolved'
  first_detected_at: string
  last_detected_at: string
  occurrence_count: number
  evidence: Record<string, unknown>
  rule_snapshot: Record<string, unknown>
  acknowledged_at: string | null
  acknowledged_by: string | null
  resolved_at: string | null
  resolved_by: string | null
  resolution_note: string | null
}

export interface RuleInput {
  name: string
  description: string | null
  rule_type: 'threshold' | 'event_type' | 'missing_reporting'
  device_type: string | null
  device_id: string | null
  severity: 'info' | 'warning' | 'critical'
  configuration: Record<string, unknown>
  enabled: boolean
}

export interface Rule extends RuleInput {
  rule_id: string
  created_at: string
  updated_at: string
}

export interface DashboardStats {
  generated_at: string

  devices: {
    total: number
    online: number
    offline: number
    unknown: number
  }

  events: {
    total: number
    last_hour: number
    last_24_hours: number
  }

  incidents: {
    total: number
    open: number
    acknowledged: number
    resolved: number
    critical_active: number
  }

  rules: {
    total: number
    enabled: number
    disabled: number
  }

  processing: {
    pending: number
    processing: number
    completed: number
    failed: number
  }

  notifications: {
    pending: number
    processing: number
    sent: number
    failed: number
  }
}

export interface IncidentEvidence {
  incident_id: string
  latest_evidence: Record<string, unknown>
  rule_snapshot: Record<string, unknown>
  events: Array<TelemetryEvent & {
    evaluation_details: Record<string, unknown>
    linked_at: string
  }>
}

export type Page =
  | 'overview'
  | 'devices'
  | 'events'
  | 'incidents'
  | 'rules'

export type ConnectionStatus =
  | 'connecting'
  | 'connected'
  | 'disconnected'
  | 'degraded'
