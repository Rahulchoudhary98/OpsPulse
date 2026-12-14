
import { useEffect, useRef, useState } from 'react'
import type { ConnectionStatus } from '../lib/types'

export function useRealtime(
  onRefresh: () => void,
) {
  const [status, setStatus] =
    useState<ConnectionStatus>('connecting')

  const [lastUpdate, setLastUpdate] =
    useState<string | null>(null)

  const refreshRef = useRef(onRefresh)

  useEffect(() => {
    refreshRef.current = onRefresh
  }, [onRefresh])

  useEffect(() => {
    const source = new EventSource('/api/v1/stream')

    let refreshTimer:
      ReturnType<typeof setTimeout> | undefined

    function refresh() {
      clearTimeout(refreshTimer)

      refreshTimer = setTimeout(() => {
        refreshRef.current()
      }, 150)
    }

    function handleUpdate(event: MessageEvent) {
      setStatus('connected')

      try {
        const payload = JSON.parse(event.data)
        setLastUpdate(payload.timestamp)
      } catch {
        setLastUpdate(new Date().toISOString())
      }

      refresh()
    }

    source.onopen = () => {
      setStatus('connected')
      refresh()
    }

    source.onerror = () => {
      setStatus('disconnected')
    }

    source.addEventListener('snapshot', handleUpdate)
    source.addEventListener('update', handleUpdate)

    source.addEventListener('stream_error', () => {
      setStatus('degraded')
    })

    // Fallback refresh also updates time-based statistics.
    const fallback = setInterval(() => {
      refreshRef.current()
    }, 15000)

    return () => {
      source.close()
      clearTimeout(refreshTimer)
      clearInterval(fallback)
    }
  }, [])

  return { status, lastUpdate }
}
