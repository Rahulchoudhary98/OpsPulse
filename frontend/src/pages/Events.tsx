
import { useState } from 'react'
import type { Device, TelemetryEvent } from '../lib/types'

import {
  Empty,
  formatTime,
  JsonView,
  Modal,
  Panel,
} from '../components/UI'

export default function Events({
  events,
  devices,
}: {
  events: TelemetryEvent[]
  devices: Device[]
}) {
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<TelemetryEvent | null>(null)

  const filtered = events.filter(event =>
    `${event.event_type} ${event.device_id} ${JSON.stringify(event.payload)}`
      .toLowerCase()
      .includes(search.toLowerCase()),
  )

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Live Event Feed</h1>
          <p>Latest received telemetry and device messages.</p>
        </div>
        <span className="live-label">LIVE FEED</span>
      </div>

      <div className="toolbar">
        <input
          placeholder="Search events or payload..."
          value={search}
          onChange={e => setSearch(e.target.value)}
        />
      </div>

      <Panel title={`Recent events (${filtered.length})`}>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Event type</th>
                <th>Device</th>
                <th>Occurred at</th>
                <th>Received at</th>
                <th>Payload</th>
              </tr>
            </thead>

            <tbody>
              {filtered.map(event => (
                <tr key={event.event_id}>
                  <td><strong>{event.event_type}</strong></td>
                  <td>
                    {devices.find(d => d.device_id === event.device_id)?.name
                      ?? event.device_id.slice(0, 8)}
                  </td>
                  <td>{formatTime(event.occurred_at)}</td>
                  <td>{formatTime(event.received_at)}</td>
                  <td>
                    <button
                      className="secondary-button"
                      onClick={() => setSelected(event)}
                    >
                      Inspect
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {filtered.length === 0 && <Empty message="No matching events" />}
      </Panel>

      {selected && (
        <Modal title="Event details" onClose={() => setSelected(null)}>
          <JsonView data={selected} />
        </Modal>
      )}
    </>
  )
}
