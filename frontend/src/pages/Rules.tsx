
import { useState } from 'react'
import type { FormEvent } from 'react'
import type { Device, Rule, RuleInput } from '../lib/types'
import { api } from '../lib/api'

import {
  Badge,
  Empty,
  JsonView,
  Modal,
  Panel,
} from '../components/UI'

const defaultConfigurations = {
  threshold: {
    event_type: 'temperature_reading',
    field: 'temperature',
    operator: 'gt',
    threshold: 80,
  },
  event_type: {
    event_type: 'motor_failure',
  },
  missing_reporting: {
    timeout_seconds: 120,
  },
}

function newRule(): RuleInput {
  return {
    name: '',
    description: null,
    rule_type: 'threshold',
    device_type: null,
    device_id: null,
    severity: 'warning',
    enabled: true,
    configuration: { ...defaultConfigurations.threshold },
  }
}

export default function Rules({
  rules,
  devices,
  refresh,
}: {
  rules: Rule[]
  devices: Device[]
  refresh: () => void
}) {
  const [editing, setEditing] = useState(false)
  const [ruleId, setRuleId] = useState<string | null>(null)
  const [form, setForm] = useState<RuleInput>(newRule())
  const [configuration, setConfiguration] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  function open(rule?: Rule) {
    const value: RuleInput = rule
      ? {
          name: rule.name,
          description: rule.description,
          rule_type: rule.rule_type,
          device_type: rule.device_type,
          device_id: rule.device_id,
          severity: rule.severity,
          configuration: rule.configuration,
          enabled: rule.enabled,
        }
      : newRule()

    setForm(value)
    setRuleId(rule?.rule_id ?? null)
    setConfiguration(JSON.stringify(value.configuration, null, 2))
    setError('')
    setEditing(true)
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setError('')

    try {
      const parsed = JSON.parse(configuration)

      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
        throw new Error('Configuration must be a JSON object')
      }

      const payload = { ...form, configuration: parsed }

      if (ruleId) {
        await api.updateRule(ruleId, payload)
      } else {
        await api.createRule(payload)
      }

      setEditing(false)
      refresh()
    } catch (err) {
      setError(String(err))
    } finally {
      setBusy(false)
    }
  }

  async function toggle(rule: Rule) {
    setError('')
    setBusy(true)

    try {
      await api.setRuleEnabled(rule.rule_id, !rule.enabled)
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
          <h1>Monitoring Rules</h1>
          <p>Configure conditions that generate incidents.</p>
        </div>

        <button className="primary-button" onClick={() => open()}>
          + Create rule
        </button>
      </div>

      {!editing && error && <div className="error">{error}</div>}

      <div className="rule-grid">
        {rules.map(rule => (
          <Panel title={rule.name} key={rule.rule_id}>
            <div className="toolbar">
              <Badge value={rule.severity} />
              <Badge value={rule.enabled ? 'enabled' : 'disabled'} />
            </div>

            <p>Type: {rule.rule_type.replaceAll('_', ' ')}</p>
            <p>Device type: {rule.device_type ?? 'All types'}</p>

            <JsonView data={rule.configuration} />

            <div className="toolbar">
              <button className="secondary-button" onClick={() => open(rule)}>
                Edit
              </button>

              <button
                className="secondary-button"
                disabled={busy}
                onClick={() => toggle(rule)}
              >
                {rule.enabled ? 'Disable' : 'Enable'}
              </button>
            </div>
          </Panel>
        ))}
      </div>

      {rules.length === 0 && <Empty message="No configured rules" />}

      {editing && (
        <Modal
          title={ruleId ? 'Edit monitoring rule' : 'Create monitoring rule'}
          onClose={() => setEditing(false)}
        >
          <form className="form-stack" onSubmit={save}>
            {error && <div className="error">{error}</div>}

            <label>
              Rule name
              <input
                required
                maxLength={150}
                value={form.name}
                onChange={e => setForm({ ...form, name: e.target.value })}
              />
            </label>

            <label>
              Description
              <input
                value={form.description ?? ''}
                onChange={e => setForm({
                  ...form,
                  description: e.target.value || null,
                })}
              />
            </label>

            <label>
              Rule type
              <select
                value={form.rule_type}
                onChange={e => {
                  const type = e.target.value as RuleInput['rule_type']
                  setForm({ ...form, rule_type: type })
                  setConfiguration(JSON.stringify(defaultConfigurations[type], null, 2))
                }}
              >
                <option value="threshold">Threshold</option>
                <option value="event_type">Event type</option>
                <option value="missing_reporting">Missing reporting</option>
              </select>
            </label>

            <label>
              Severity
              <select
                value={form.severity}
                onChange={e => setForm({
                  ...form,
                  severity: e.target.value as RuleInput['severity'],
                })}
              >
                <option value="info">Info</option>
                <option value="warning">Warning</option>
                <option value="critical">Critical</option>
              </select>
            </label>

            <label>
              Device type (optional)
              <input
                value={form.device_type ?? ''}
                onChange={e => setForm({
                  ...form,
                  device_type: e.target.value || null,
                })}
              />
            </label>

            <label>
              Specific device
              <select
                value={form.device_id ?? ''}
                onChange={e => setForm({
                  ...form,
                  device_id: e.target.value || null,
                })}
              >
                <option value="">All applicable devices</option>
                {devices.map(device => (
                  <option key={device.device_id} value={device.device_id}>
                    {device.name}
                  </option>
                ))}
              </select>
            </label>

            <label>
              Rule configuration (JSON)
              <textarea
                className="configuration-editor"
                rows={8}
                value={configuration}
                onChange={e => setConfiguration(e.target.value)}
              />
            </label>

            <label className="checkbox-label">
              <input
                type="checkbox"
                checked={form.enabled}
                onChange={e => setForm({ ...form, enabled: e.target.checked })}
              />
              Enabled
            </label>

            <button className="primary-button" disabled={busy} type="submit">
              {busy ? 'Saving...' : 'Save rule'}
            </button>
          </form>
        </Modal>
      )}
    </>
  )
}
