
import { useState } from 'react'
import type { Device, Incident, IncidentEvidence } from '../lib/types'
import { api } from '../lib/api'

import {
  Badge,
  Empty,
  formatTime,
  JsonView,
  Modal,
  Panel,
} from '../components/UI'

export default function Incidents({
  incidents,
  devices,
  refresh,
}: {
  incidents: Incident[]
  devices: Device[]
  refresh: () => void
}) {
  const [status, setStatus] = useState('all')
  const [severity, setSeverity] = useState('all')
  const [selected, setSelected] = useState<string | null>(null)
  const [evidence, setEvidence] = useState<IncidentEvidence | null>(null)
  const [operator, setOperator] = useState('operator-01')
  const [note, setNote] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const incident = incidents.find(i => i.incident_id === selected)

  const filtered = incidents.filter(i =>
    (status === 'all' || i.status === status)
    && (severity === 'all' || i.severity === severity),
  )

  async function inspect(id: string) {
    setSelected(id)
    setEvidence(null)
    setError('')
    setNote('')

    try {
      setEvidence(await api.evidence(id))
    } catch (err) {
      setError(String(err))
    }
  }

  async function perform(action: 'acknowledge' | 'resolve') {
    if (!selected || !operator.trim()) return

    setBusy(true)
    setError('')

    try {
      if (action === 'acknowledge') {
        await api.acknowledge(selected, operator.trim())
      } else {
        await api.resolve(selected, operator.trim(), note)
      }

      refresh()
    } catch (err) {
      setError(String(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Incident Management</h1>
          <p>Investigate, acknowledge and resolve operational alerts.</p>
        </div>
      </div>

      <div className="toolbar">
        <select value={status} onChange={e => setStatus(e.target.value)}>
          <option value="all">All statuses</option>
          <option value="open">Open</option>
          <option value="acknowledged">Acknowledged</option>
          <option value="resolved">Resolved</option>
        </select>

        <select value={severity} onChange={e => setSeverity(e.target.value)}>
          <option value="all">All severities</option>
          <option value="critical">Critical</option>
          <option value="warning">Warning</option>
          <option value="info">Info</option>
        </select>
      </div>

      <Panel title={`Incidents (${filtered.length})`}>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Incident</th>
                <th>Device</th>
                <th>Severity</th>
                <th>Status</th>
                <th>Occurrences</th>
                <th>Last detected</th>
                <th>Action</th>
              </tr>
            </thead>

            <tbody>
              {filtered.map(i => (
                <tr key={i.incident_id}>
                  <td><strong>{i.title}</strong></td>
                  <td>
                    {devices.find(d => d.device_id === i.device_id)?.name
                      ?? i.device_id.slice(0, 8)}
                  </td>
                  <td><Badge value={i.severity} /></td>
                  <td><Badge value={i.status} /></td>
                  <td>{i.occurrence_count}</td>
                  <td>{formatTime(i.last_detected_at)}</td>
                  <td>
                    <button
                      className="secondary-button"
                      onClick={() => inspect(i.incident_id)}
                    >
                      Investigate
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {filtered.length === 0 && <Empty message="No matching incidents" />}
      </Panel>

      {incident && (
        <Modal title={incident.title} onClose={() => setSelected(null)}>
          <div className="toolbar">
            <Badge value={incident.severity} />
            <Badge value={incident.status} />
          </div>

          {error && <div className="error">{error}</div>}

          <p>Occurrences: {incident.occurrence_count}</p>
          <p>First detected: {formatTime(incident.first_detected_at)}</p>

          <h3>Latest evidence</h3>
          <JsonView data={evidence?.latest_evidence ?? incident.evidence} />

          <h3>Rule snapshot</h3>
          <JsonView data={evidence?.rule_snapshot ?? incident.rule_snapshot} />

          <h3>Supporting events</h3>
          <JsonView data={evidence?.events ?? []} />

          {incident.status !== 'resolved' && (
            <div className="form-stack">
              <label>
                Operator
                <input value={operator} onChange={e => setOperator(e.target.value)} />
              </label>

              <label>
                Resolution note
                <textarea value={note} onChange={e => setNote(e.target.value)} />
              </label>

              <div className="toolbar">
                {incident.status === 'open' && (
                  <button
                    className="secondary-button"
                    disabled={busy || !operator.trim()}
                    onClick={() => perform('acknowledge')}
                  >
                    Acknowledge
                  </button>
                )}

                <button
                  className="primary-button"
                  disabled={busy || !operator.trim()}
                  onClick={() => perform('resolve')}
                >
                  Resolve incident
                </button>
              </div>
            </div>
          )}

          {incident.status === 'resolved' && (
            <p>
              Resolved by {incident.resolved_by}.
              {' '}{incident.resolution_note}
            </p>
          )}
        </Modal>
      )}
    </>
  )
}
