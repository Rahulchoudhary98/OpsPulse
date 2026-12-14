
import {
  Cpu,
  WifiOff,
  Activity,
  ShieldAlert,
  CheckCircle2,
  AlertTriangle,
  Bell,
  Radio,
} from 'lucide-react'

import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  Tooltip,
} from 'recharts'

import type {
  DashboardStats,
  Device,
  Incident,
} from '../lib/types'

import {
  Metric,
  Panel,
  Badge,
  Empty,
  formatTime,
} from '../components/UI'

export default function Overview({
  stats,
  devices,
  incidents,
  openIncidents,
}: {
  stats: DashboardStats
  devices: Device[]
  incidents: Incident[]
  openIncidents: () => void
}) {
  const fleet = [
    { name: 'Online', value: stats.devices.online, color: '#22c55e' },
    { name: 'Offline', value: stats.devices.offline, color: '#ef4444' },
    { name: 'Unknown', value: stats.devices.unknown, color: '#64748b' },
  ]

  const active = incidents
    .filter(i => i.status !== 'resolved')
    .slice(0, 5)

  const processing = [
    { label: 'Completed', value: stats.processing.completed, color: 'green' },
    { label: 'Pending', value: stats.processing.pending, color: 'yellow' },
    { label: 'Processing', value: stats.processing.processing, color: 'cyan' },
    { label: 'Failed', value: stats.processing.failed, color: 'red' },
  ]

  const totalJobs = processing.reduce(
    (sum, item) => sum + item.value,
    0,
  )

  return (
    <>
      <div className="page-heading">
        <div>
          <h1>Operations Overview</h1>
          <p>Monitor fleet health and system performance.</p>
        </div>
        <span className="live-label">LIVE MONITORING</span>
      </div>

      <div className="metric-grid">
        <Metric
          label="Fleet devices"
          value={stats.devices.total}
          icon={<Cpu />}
          subtitle={`${stats.devices.online} online`}
        />

        <Metric
          label="Offline devices"
          value={stats.devices.offline}
          icon={<WifiOff />}
          color="red"
          subtitle="Missing device reports"
        />

        <Metric
          label="Events received"
          value={stats.events.total}
          icon={<Radio />}
          subtitle={`${stats.events.last_hour} in the last hour`}
        />

        <Metric
          label="Active incidents"
          value={stats.incidents.open + stats.incidents.acknowledged}
          icon={<ShieldAlert />}
          color="yellow"
          subtitle={`${stats.incidents.critical_active} critical`}
        />

        <Metric
          label="Completed jobs"
          value={stats.processing.completed}
          icon={<CheckCircle2 />}
          color="green"
        />

        <Metric
          label="Processing backlog"
          value={stats.processing.pending + stats.processing.processing}
          icon={<Activity />}
        />

        <Metric
          label="Notifications sent"
          value={stats.notifications.sent}
          icon={<Bell />}
          color="green"
        />

        <Metric
          label="Failed notifications"
          value={stats.notifications.failed}
          icon={<AlertTriangle />}
          color="red"
        />
      </div>

      <div className="two-column">
        <Panel title="Fleet health">
          <div className="chart-container">
            {stats.devices.total > 0 ? (
              <ResponsiveContainer width="100%" height={220}>
                <PieChart>
                  <Pie
                    data={fleet}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={62}
                    outerRadius={90}
                    stroke="none"
                  >
                    {fleet.map(item => (
                      <Cell key={item.name} fill={item.color} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <Empty message="No registered devices" />
            )}
          </div>

          <div className="chart-legend">
            {fleet.map(item => (
              <div key={item.name}>
                <span style={{ background: item.color }} />
                {item.name}: {item.value}
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="Event processing pipeline">
          {processing.map(item => (
            <div className="progress-item" key={item.label}>
              <div>
                <span>{item.label}</span>
                <strong className={item.color}>{item.value}</strong>
              </div>

              <div className="progress-track">
                <div
                  className={`progress-fill ${item.color}`}
                  style={{
                    width: `${totalJobs ? item.value / totalJobs * 100 : 0}%`,
                  }}
                />
              </div>
            </div>
          ))}
        </Panel>
      </div>

      <Panel title="Recent active incidents">
        {active.length === 0 && (
          <Empty message="No active incidents" />
        )}

        {active.map(incident => (
          <div className="incident-summary" key={incident.incident_id}>
            <ShieldAlert size={20} className="yellow" />

            <div className="grow">
              <strong>{incident.title}</strong>
              <small>
                {devices.find(d => d.device_id === incident.device_id)?.name
                  ?? incident.device_id}
                {' · '}
                {formatTime(incident.last_detected_at)}
              </small>
            </div>

            <Badge value={incident.severity} />
            <Badge value={incident.status} />
          </div>
        ))}

        <button className="secondary-button" onClick={openIncidents}>
          View all incidents
        </button>
      </Panel>
    </>
  )
}
