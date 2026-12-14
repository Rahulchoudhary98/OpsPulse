
import type {
  Device,
  TelemetryEvent,
  Incident,
  Rule,
  RuleInput,
  DashboardStats,
  IncidentEvidence,
} from './types'

const BASE = '/api/v1'

async function request<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  })

  if (!response.ok) {
    const body = await response.json().catch(() => null)

    const detail = body?.detail

    throw new Error(
      typeof detail === 'string'
        ? detail
        : detail
          ? JSON.stringify(detail)
          : `Request failed: ${response.status}`,
    )
  }

  return response.json() as Promise<T>
}

export const api = {
  stats: () =>
    request<DashboardStats>('/dashboard/stats'),

  devices: () =>
    request<Device[]>('/devices?limit=500'),

  events: () =>
    request<TelemetryEvent[]>('/events?limit=100'),

  incidents: () =>
    request<Incident[]>('/incidents?limit=500'),

  rules: () =>
    request<Rule[]>('/rules?limit=500'),

  evidence: (id: string) =>
    request<IncidentEvidence>(
      `/incidents/${id}/evidence`,
    ),

  acknowledge: (id: string, operator: string) =>
    request<Incident>(
      `/incidents/${id}/acknowledge`,
      {
        method: 'POST',
        body: JSON.stringify({ operator }),
      },
    ),

  resolve: (
    id: string,
    operator: string,
    resolutionNote: string,
  ) =>
    request<Incident>(
      `/incidents/${id}/resolve`,
      {
        method: 'POST',
        body: JSON.stringify({
          operator,
          resolution_note: resolutionNote,
        }),
      },
    ),

  createRule: (rule: RuleInput) =>
    request<Rule>('/rules', {
      method: 'POST',
      body: JSON.stringify(rule),
    }),

  updateRule: (id: string, rule: RuleInput) =>
    request<Rule>(`/rules/${id}`, {
      method: 'PUT',
      body: JSON.stringify(rule),
    }),

  setRuleEnabled: (id: string, enabled: boolean) =>
    request<Rule>(`/rules/${id}/enabled`, {
      method: 'PATCH',
      body: JSON.stringify({ enabled }),
    }),
}
