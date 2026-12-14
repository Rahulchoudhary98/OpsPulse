
import type { ReactNode } from 'react'
import {
  Activity,
  LayoutDashboard,
  Cpu,
  Radio,
  ShieldAlert,
  Settings2,
  RefreshCw,
  Wifi,
} from 'lucide-react'

import type {
  Page,
  ConnectionStatus,
} from '../lib/types'

import { formatTime } from './UI'

const navigation = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard },
  { id: 'devices', label: 'Devices', icon: Cpu },
  { id: 'events', label: 'Live Events', icon: Radio },
  { id: 'incidents', label: 'Incidents', icon: ShieldAlert },
  { id: 'rules', label: 'Rules', icon: Settings2 },
] as const

export default function Layout({
  page,
  setPage,
  status,
  lastUpdate,
  refresh,
  children,
}: {
  page: Page
  setPage: (page: Page) => void
  status: ConnectionStatus
  lastUpdate: string | null
  refresh: () => void
  children: ReactNode
}) {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <Activity size={25} />
          </div>

          <div>
            <strong>OpsPulse</strong>
            <small>Operations Platform</small>
          </div>
        </div>

        <div className="nav-heading">WORKSPACE</div>

        <nav>
          {navigation.map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              className={`nav-item ${page === id ? 'active' : ''}`}
              onClick={() => setPage(id)}
            >
              <Icon size={19} />
              {label}
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <span className={`status-dot ${status}`} />
          {status}
          <small>OpsPulse v0.1.0</small>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div>
            <strong>Fleet Operations Center</strong>
            <small>Real-time monitoring and incident response</small>
          </div>

          <div className="topbar-actions">
            <span className={`connection ${status}`}>
              <Wifi size={15} />
              {status}
            </span>

            <button
              className="secondary-button"
              onClick={refresh}
            >
              <RefreshCw size={15} />
              Refresh
            </button>
          </div>
        </header>

        <div className="page-content">
          {children}

          <footer className="page-footer">
            Last stream update: {formatTime(lastUpdate)}
          </footer>
        </div>
      </main>
    </div>
  )
}
