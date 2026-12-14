
import type { ReactNode } from 'react'
import { X } from 'lucide-react'

export function Badge({ value }: { value: string }) {
  return (
    <span className={`badge badge-${value.toLowerCase()}`}>
      {value.replaceAll('_', ' ')}
    </span>
  )
}

export function formatTime(value: string | null) {
  return value
    ? new Date(value).toLocaleString()
    : 'Never'
}

export function Metric({
  label,
  value,
  icon,
  color = 'cyan',
  subtitle,
}: {
  label: string
  value: number | string
  icon: ReactNode
  color?: string
  subtitle?: string
}) {
  return (
    <div className="metric">
      <div className="metric-header">
        <span>{label}</span>
        <span className={`metric-icon ${color}`}>
          {icon}
        </span>
      </div>

      <div className={`metric-value ${color}`}>
        {value}
      </div>

      {subtitle && <small>{subtitle}</small>}
    </div>
  )
}

export function Panel({
  title,
  children,
}: {
  title: string
  children: ReactNode
}) {
  return (
    <section className="panel">
      <h3>{title}</h3>
      {children}
    </section>
  )
}

export function Empty({ message }: { message: string }) {
  return <div className="empty">{message}</div>
}

export function Modal({
  title,
  onClose,
  children,
}: {
  title: string
  onClose: () => void
  children: ReactNode
}) {
  return (
    <div className="modal-overlay">
      <section
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-label={title}
      >
        <div className="modal-header">
          <h2>{title}</h2>
          <button
            className="icon-button"
            onClick={onClose}
            aria-label="Close dialog"
          >
            <X size={20} />
          </button>
        </div>
        {children}
      </section>
    </div>
  )
}

export function JsonView({ data }: { data: unknown }) {
  return (
    <pre className="json-view">
      {JSON.stringify(data, null, 2)}
    </pre>
  )
}
