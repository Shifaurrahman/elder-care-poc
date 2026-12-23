import { useState } from 'react'
import { api } from '../api.js'

const STATUS_STYLE = {
  pending: 'bg-amber-100 text-amber-800',
  approved: 'bg-teal-100 text-teal-800',
  rejected: 'bg-red-100 text-red-700',
}

const NOT_A_TYPE = {
  Age: 'Age is calculated from the date of birth. It is not stored as a type.',
}

const POLICY_OVERRIDE = {
  Occupation: 'The Core ontology excludes occupations from personal information.',
}

const FIELD_TYPES = ['string', 'text', 'date', 'datetime', 'integer', 'decimal',
  'boolean', 'object', 'uuid', 'CodeableConcept', 'Quantity']

function formatAttributes(attrs) {
  return Object.entries(attrs || {}).map(([name, type]) => `${name}: ${type}`).join('\n')
}

function parseAttributes(text) {
  const out = {}
  for (const line of text.split('\n')) {
    const [name, ...rest] = line.split(':')
    const type = rest.join(':').trim()
    if (name && name.trim() && type) out[name.trim()] = type
  }
  return out
}

export default function AmendmentCard({ a, perms, onDone, onError }) {
  const isField = a.change.kind === 'add_field'
  const pending = a.status === 'pending'
  const canDecide = pending && perms.approve_amendment
  const blocked = !isField && NOT_A_TYPE[a.suggested_type]
  const needsOverride = !isField && !!POLICY_OVERRIDE[a.suggested_type]

  const [entityName, setEntityName] = useState(a.entity_name)
  const [relationship, setRelationship] = useState(a.relationship_name)
  const [description, setDescription] = useState(a.change.description || '')
  const [attrText, setAttrText] = useState(formatAttributes(a.change.attributes))
  const [requiredText, setRequiredText] = useState('')
  const [fieldName, setFieldName] = useState(a.change.field || '')
  const [fieldType, setFieldType] = useState(a.change.type || 'string')
  const [override, setOverride] = useState(false)
  const [evidence, setEvidence] = useState(null)
  const [busy, setBusy] = useState(false)

  async function act(path, body) {
    setBusy(true)
    try {
      return await api(path, { method: 'POST', body: body ? JSON.stringify(body) : undefined })
    } catch (err) {
      onError(err.message)
      return null
    } finally {
      setBusy(false)
    }
  }

  async function showEvidence() {
    if (evidence) {
      setEvidence(null)
      return
    }
    try {
      setEvidence(await api(`/ontology/amendments/${a.id}/evidence`))
    } catch (err) {
      onError(err.message)
    }
  }

  async function approve() {
    let body
    if (isField) {
      body = {
        entity_name: a.change.target,
        field_name: fieldName.trim(),
        field_type: fieldType,
      }
    } else {
      const attributes = parseAttributes(attrText)
      if (Object.keys(attributes).length === 0) {
        onError('Add at least one field, for example "name: string".')
        return
      }
      body = {
        entity_name: entityName,
        relationship_name: relationship,
        description,
        attributes,
        required: requiredText.split(',').map((s) => s.trim()).filter(Boolean),
        policy_override: override,
      }
    }
    const res = await act(`/ontology/amendments/${a.id}/approve`, body)
    if (res) onDone(`Amendment ${a.id} approved. Version ${res.new_version} created. Activate it to use it.`)
  }

  async function reject() {
    const res = await act(`/ontology/amendments/${a.id}/reject`)
    if (res) onDone(`Amendment ${a.id} rejected.`)
  }

  return (
    <div className="bg-white border rounded-xl p-5 space-y-3">
      <div className="flex justify-between items-center">
        <span className="font-semibold">
          {isField ? `New field on ${a.change.target}` : `Proposed type: ${a.suggested_type}`}
        </span>
        <span className={`text-xs px-2 py-1 rounded ${STATUS_STYLE[a.status] || ''}`}>{a.status}</span>
      </div>

      <p className="text-sm text-slate-600">{a.reason}</p>
      <p className="text-xs text-slate-500">
        Evidence: {a.evidence_count} fact(s)
        {a.new_version ? ` · created version ${a.new_version}` : ''}
      </p>

      {pending && blocked && (
        <p className="text-xs text-red-600">Not a type: {blocked} Reject this proposal.</p>
      )}
      {pending && needsOverride && (
        <p className="text-xs text-amber-700">Policy: {POLICY_OVERRIDE[a.suggested_type]}</p>
      )}

      {canDecide && isField && (
        <div className="space-y-2">
          <label className="block text-sm">
            <span className="text-slate-500">Field name (lowercase start, letters and digits)</span>
            <input
              value={fieldName}
              onChange={(e) => setFieldName(e.target.value)}
              className="mt-1 w-full border rounded px-3 py-1.5"
            />
          </label>
          <label className="block text-sm">
            <span className="text-slate-500">Field type</span>
            <select
              value={fieldType}
              onChange={(e) => setFieldType(e.target.value)}
              className="mt-1 w-full border rounded px-3 py-1.5 bg-white"
            >
              {FIELD_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </label>
        </div>
      )}

      {canDecide && !isField && !blocked && (
        <div className="space-y-2">
          <label className="block text-sm">
            <span className="text-slate-500">Type name</span>
            <input
              value={entityName}
              onChange={(e) => setEntityName(e.target.value)}
              className="mt-1 w-full border rounded px-3 py-1.5"
            />
          </label>
          <label className="block text-sm">
            <span className="text-slate-500">Relationship from Resident</span>
            <input
              value={relationship}
              onChange={(e) => setRelationship(e.target.value)}
              className="mt-1 w-full border rounded px-3 py-1.5"
            />
          </label>
          <label className="block text-sm">
            <span className="text-slate-500">Description</span>
            <input
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="mt-1 w-full border rounded px-3 py-1.5"
            />
          </label>
          <label className="block text-sm">
            <span className="text-slate-500">Fields (one per line, name: type)</span>
            <textarea
              rows={4}
              value={attrText}
              onChange={(e) => setAttrText(e.target.value)}
              className="mt-1 w-full border rounded px-3 py-1.5 font-mono text-xs"
            />
          </label>
          <label className="block text-sm">
            <span className="text-slate-500">Required fields (comma separated, optional)</span>
            <input
              value={requiredText}
              onChange={(e) => setRequiredText(e.target.value)}
              placeholder="for example: text"
              className="mt-1 w-full border rounded px-3 py-1.5"
            />
          </label>
          {needsOverride && (
            <label className="flex items-center gap-2 text-sm text-amber-800">
              <input
                type="checkbox"
                checked={override}
                onChange={(e) => setOverride(e.target.checked)}
              />
              Override policy and approve anyway
            </label>
          )}
        </div>
      )}

      {!canDecide && (
        <div className="text-sm text-slate-700 space-y-1">
          {isField ? (
            <p><span className="text-slate-500">Field:</span> {a.change.field} ({a.change.type})</p>
          ) : (
            <>
              <p><span className="text-slate-500">Type:</span> {a.entity_name}</p>
              <p><span className="text-slate-500">Relationship:</span> {a.relationship_name}</p>
              <p>
                <span className="text-slate-500">Fields:</span>{' '}
                {Object.keys(a.change.attributes || {}).join(', ') || 'none'}
              </p>
            </>
          )}
        </div>
      )}

      {evidence && (
        <ul className="text-sm space-y-2 bg-slate-50 rounded p-3">
          {evidence.length === 0 && <li className="text-slate-500">No evidence linked.</li>}
          {evidence.map((e) => (
            <li key={e.candidate_id}>
              <span className="font-medium">{e.filename}</span>, page {e.page ?? '-'}:{' '}
              <span className="italic">"{e.excerpt}"</span>
            </li>
          ))}
        </ul>
      )}

      <div className="flex gap-2 flex-wrap pt-1">
        <button
          onClick={showEvidence}
          className="border text-sm px-3 py-1.5 rounded hover:bg-slate-50"
        >
          {evidence ? 'Hide evidence' : 'Show evidence'}
        </button>
        {canDecide && !blocked && (
          <button
            onClick={approve}
            disabled={busy || (needsOverride && !override)}
            className="bg-teal-600 text-white text-sm px-3 py-1.5 rounded hover:bg-teal-700 disabled:opacity-50"
          >
            Approve
          </button>
        )}
        {canDecide && (
          <button
            onClick={reject}
            disabled={busy}
            className="border border-red-300 text-red-700 text-sm px-3 py-1.5 rounded hover:bg-red-50 disabled:opacity-50"
          >
            Reject
          </button>
        )}
      </div>
    </div>
  )
}