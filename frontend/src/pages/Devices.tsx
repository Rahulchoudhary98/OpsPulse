
import { useState } from 'react'
import type { Device } from '../lib/types'
import { Badge, Empty, formatTime, Panel } from '../components/UI'

export default function Devices({ devices }: { devices: Device[] }) {
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('all')

  const filtered = devices.filter(device =>
    `${device.name} ${device.device_type} ${device.location ?? ''}`
      .toLowerCase()
      .includes(search.toLowerCase())
    && (status === 'all' || device.status === status),
  )

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Fleet Devices</h1>
          <p>Monitor registered devices and connectivity.</p>
        </div>
      </div>

      <div className="toolbar">
        <input
          placeholder="Search devices..."
          value={search}
          onChange={e => setSearch(e.target.value)}
        />

        <select value={status} onChange={e => setStatus(e.target.value)}>
          <option value="all">All statuses</option>
          <option value="online">Online</option>
          <option value="offline">Offline</option>
          <option value="unknown">Unknown</option>
        </select>
      </div>

      <Panel title={`Devices (${filtered.length})`}>
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th>Device</th>
                <th>Type</th>
                <th>Location</th>
                <th>Status</th>
                <th>Last report</th>
                <th>Last event</th>
              </tr>
            </thead>

            <tbody>
              {filtered.map(device => (
                <tr key={device.device_id}>
                  <td>
                    <strong>{device.name}</strong>
                    <small>{device.device_id.slice(0, 8)}...</small>
                  </td>
                  <td>{device.device_type}</td>
                  <td>{device.location ?? '—'}</td>
                  <td><Badge value={device.status} /></td>
                  <td>{formatTime(device.last_seen_at)}</td>
                  <td>{formatTime(device.last_event_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {filtered.length === 0 && <Empty message="No matching devices" />}
      </Panel>
    </>
  )
}
