
import { useCallback, useEffect, useRef, useState } from 'react'

import { api } from './lib/api'
import { useRealtime } from './hooks/useRealtime'

import type {
  DashboardStats,
  Device,
  TelemetryEvent,
  Incident,
  Rule,
  Page,
} from './lib/types'

import Layout from './components/Layout'
import Overview from './pages/Overview'
import Devices from './pages/Devices'
import Events from './pages/Events'
import Incidents from './pages/Incidents'
import Rules from './pages/Rules'

import './App.css'

export default function App() {
  const [page, setPage] = useState<Page>('overview')

  const [stats, setStats] = useState<DashboardStats | null>(null)
  const [devices, setDevices] = useState<Device[]>([])
  const [events, setEvents] = useState<TelemetryEvent[]>([])
  const [incidents, setIncidents] = useState<Incident[]>([])
  const [rules, setRules] = useState<Rule[]>([])
  const [error, setError] = useState('')

  const refreshing = useRef(false)
  const refreshPending = useRef(false)

  const refresh = useCallback(async () => {
    if (refreshing.current) {
      refreshPending.current = true
      return
    }

    refreshing.current = true

    try {
      do {
        refreshPending.current = false

        const [s, d, e, i, r] = await Promise.all([
          api.stats(),
          api.devices(),
          api.events(),
          api.incidents(),
          api.rules(),
        ])

        setStats(s)
        setDevices(d)
        setEvents(e)
        setIncidents(i)
        setRules(r)
        setError('')
      } while (refreshPending.current)
    } catch (err) {
      setError(
        err instanceof Error ? err.message : String(err),
      )
    } finally {
      refreshing.current = false
    }
  }, [])

  const { status, lastUpdate } = useRealtime(refresh)

  useEffect(() => {
    void refresh()
  }, [refresh])

  return (
    <Layout
      page={page}
      setPage={setPage}
      status={status}
      lastUpdate={lastUpdate}
      refresh={refresh}
    >
      {error && (
        <div className="error">
          Unable to refresh dashboard: {error}
          {' '}Previously loaded data may be stale.
        </div>
      )}

      {!stats && !error && (
        <div className="empty">Loading OpsPulse...</div>
      )}

      {page === 'overview' && stats && (
        <Overview
          stats={stats}
          devices={devices}
          incidents={incidents}
          openIncidents={() => setPage('incidents')}
        />
      )}

      {page === 'devices' && <Devices devices={devices} />}

      {page === 'events' && (
        <Events events={events} devices={devices} />
      )}

      {page === 'incidents' && (
        <Incidents
          incidents={incidents}
          devices={devices}
          refresh={refresh}
        />
      )}

      {page === 'rules' && (
        <Rules rules={rules} devices={devices} refresh={refresh} />
      )}
    </Layout>
  )
}
