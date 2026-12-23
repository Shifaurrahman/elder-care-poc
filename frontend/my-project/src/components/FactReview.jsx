import { useEffect, useState, useCallback } from 'react'
import { api } from '../api.js'

const STATUS_STYLE = {
  unverified: 'bg-amber-100 text-amber-800',
  needs_review: 'bg-orange-100 text-orange-800',
  approved: 'bg-teal-100 text-teal-800',
  rejected: 'bg-red-100 text-red-700',
  needs_amendment: 'bg-violet-100 text-violet-800',
  amendment_accepted: 'bg-indigo-100 text-indigo-800',
  written: 'bg-slate-200 text-slate-700',
}

const FILTERS = ['unverified', 'needs_review', 'needs_amendment', 'amendment_accepted', 'approved', 'rejected', 'all']
const OPEN = ['unverified', 'needs_review', 'needs_amendment', 'amendment_accepted']

export default function FactReview({ residentId, canReview, refreshKey }) {
  const [documents, setDocuments] = useState([])
  const [docId, setDocId] = useState('')
  const [candidates, setCandidates] = useState([])
  const [types, setTypes] = useState([])
  const [filter, setFilter] = useState('unverified')
  const [loading, setLoading] = useState(false)
  const [busyId, setBusyId] = useState(null)
  const [error, setError] = useState('')

  const [editingId, setEditingId] = useState(null)
  const [draft, setDraft] = useState({})
  const [editError, setEditError] = useState('')
  const [saving, setSaving] = useState(false)

  const [changingId, setChangingId] = useState(null)
  const [changeType, setChangeType] = useState('')
  const [changeJson, setChangeJson] = useState('')
  const [changeError, setChangeError] = useState('')

  // Only types that can hold a fact (the backend excludes abstract types and Resident)
  useEffect(() => {
    api('/ontology/active')
      .then((data) => setTypes(data.storableTypes || []))
      .catch(() => setTypes([]))
  }, [])

  const loadDocuments = useCallback(async () => {
    try {
      const docs = await api(`/residents/${residentId}/documents`)
      setDocuments(docs)
      setDocId((current) => {
        if (current && docs.some((d) => String(d.id) === current)) return current
        return docs[0] ? String(docs[0].id) : ''
      })
    } catch (err) {
      setError(err.message)
    }
  }, [residentId])

  useEffect(() => {
    loadDocuments()
  }, [loadDocuments, refreshKey])

  const loadCandidates = useCallback(async () => {
    if (!docId) {
      setCandidates([])
      return
    }
    setLoading(true)
    setError('')
    try {
      setCandidates(await api(`/documents/${docId}/candidates`))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [docId])

  useEffect(() => {
    loadCandidates()
  }, [loadCandidates, refreshKey])

  function refreshAll() {
    loadDocuments()
    loadCandidates()
  }

  // Runs one review action. Returns true on success so the caller can close its form.
  async function act(c, path, body) {
    setBusyId(c.id)
    setError('')
    try {
      await api(`/candidates/${c.id}/${path}`, {
        method: 'POST',
        body: body ? JSON.stringify(body) : undefined,
      })
      await loadCandidates()
      return true
    } catch (err) {
      setError(err.message)
      return false
    } finally {
      setBusyId(null)
    }
  }

  function startEdit(c) {
    setEditingId(c.id)
    setDraft({ ...c.values })
    setEditError('')
  }

  function cancelEdit() {
    setEditingId(null)
    setDraft({})
    setEditError('')
  }

  async function saveEdit(c) {
    setSaving(true)
    setEditError('')
    try {
      await api(`/candidates/${c.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ values: draft }),
      })
      cancelEdit()
      await loadCandidates()
    } catch (err) {
      setEditError(err.message)
    } finally {
      setSaving(false)
    }
  }

  function startChange(c) {
    setChangingId(c.id)
    setChangeType(types[0] || '')
    setChangeJson(JSON.stringify(c.values, null, 2))
    setChangeError('')
  }

  function cancelChange() {
    setChangingId(null)
    setChangeError('')
  }

  async function saveChange(c) {
    let values
    try {
      values = JSON.parse(changeJson)
    } catch {
      setChangeError('Values must be valid JSON, for example {"substance": "Penicillin"}')
      return
    }
    const ok = await act(c, 'reclassify', { entity_type: changeType, values })
    if (ok) cancelChange()
    else setChangeError('Not saved. See the message at the top of the panel.')
  }

  // Wording depends on the gap: a whole new type, or a new field on an existing type
  function proposalLabel(c) {
    const isNewType = c.entity_type === 'Other' || (c.reason || '').startsWith('Unknown entity type')
    return isNewType ? 'Propose as new type' : 'Propose as new field'
  }

  const counts = candidates.reduce((acc, c) => {
    acc[c.status] = (acc[c.status] || 0) + 1
    return acc
  }, {})

  const visible = filter === 'all' ? candidates : candidates.filter((c) => c.status === filter)

  return (
    <div className="bg-white rounded-xl shadow p-6 space-y-4">
      <div className="flex justify-between items-start gap-3">
        <div>
          <h3 className="text-lg font-semibold">Fact review</h3>
          <p className="text-sm text-slate-500">
            Check each fact against its source quote. Only approved facts go into the knowledge graph.
          </p>
        </div>
        <button
          onClick={refreshAll}
          className="text-sm text-slate-600 border rounded px-3 py-1 hover:bg-slate-50"
        >
          Refresh
        </button>
      </div>

      <div className="flex gap-3">
        <select
          value={docId}
          onChange={(e) => setDocId(e.target.value)}
          className="flex-1 border rounded px-3 py-2 bg-white text-sm"
        >
          {documents.length === 0 && <option value="">No documents</option>}
          {documents.map((d) => (
            <option key={d.id} value={d.id}>{d.filename}</option>
          ))}
        </select>
        <select
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
          className="border rounded px-3 py-2 bg-white text-sm"
        >
          {FILTERS.map((f) => (
            <option key={f} value={f}>
              {f === 'all' ? 'All' : f.replace(/_/g, ' ')}
              {f !== 'all' && counts[f] ? ` (${counts[f]})` : ''}
            </option>
          ))}
        </select>
      </div>

      {error && <p className="text-red-600 text-sm">{error}</p>}
      {loading && <p className="text-slate-500 text-sm">Loading facts...</p>}

      {!loading && docId && visible.length === 0 && (
        <p className="text-slate-500 text-sm">No facts in this view.</p>
      )}

      <div className="space-y-3">
        {visible.map((c) => {
          const isEditing = editingId === c.id
          const isChanging = changingId === c.id
          const open = OPEN.includes(c.status)
          const busy = busyId === c.id

          return (
            <div key={c.id} className="border rounded-lg p-4 space-y-2">
              <div className="flex justify-between items-center">
                <span className="font-medium">
                  {c.entity_type === 'Other' && c.suggested_type
                    ? `Other · suggested: ${c.suggested_type}`
                    : c.entity_type}
                </span>
                <span className={`text-xs px-2 py-1 rounded ${STATUS_STYLE[c.status] || ''}`}>
                  {c.status.replace(/_/g, ' ')}
                </span>
              </div>

              {isEditing ? (
                <div className="space-y-2">
                  {Object.keys(draft).map((key) => (
                    <label key={key} className="block text-sm">
                      <span className="text-slate-500">{key}</span>
                      <input
                        value={draft[key] ?? ''}
                        onChange={(e) => setDraft({ ...draft, [key]: e.target.value })}
                        className="mt-1 w-full border rounded px-3 py-1.5"
                      />
                    </label>
                  ))}
                  {editError && <p className="text-red-600 text-sm">{editError}</p>}
                </div>
              ) : (
                <ul className="text-sm text-slate-700 space-y-0.5">
                  {Object.entries(c.values).map(([key, value]) => (
                    <li key={key}>
                      <span className="text-slate-500">{key}:</span> {String(value)}
                    </li>
                  ))}
                </ul>
              )}

              {c.excerpt && (
                <blockquote
                  className={`text-sm italic border-l-4 pl-3 ${
                    c.excerpt_verified ? 'border-slate-300 text-slate-600' : 'border-red-400 text-red-600'
                  }`}
                >
                  "{c.excerpt}"
                  {!c.excerpt_verified && (
                    <span className="block not-italic text-xs">
                      This quote was not found in the document. Check the source carefully.
                    </span>
                  )}
                </blockquote>
              )}

              <p className="text-xs text-slate-500">
                Page {c.page ?? '-'} · Confidence {c.confidence != null ? Math.round(c.confidence * 100) + '%' : '-'}
              </p>

              {c.status === 'needs_review' && (
                <p className="text-xs text-orange-700">
                  The quote was not found in the document. Check the source before deciding.
                </p>
              )}
              {c.status === 'needs_amendment' && (
                <p className="text-xs text-violet-700">
                  Not in the ontology yet. Propose it for the care manager to decide,
                  or change its type if the model labelled it wrongly.
                </p>
              )}
              {c.status === 'amendment_accepted' && (
                <p className="text-xs text-indigo-700">
                  Proposed for the care manager to decide.
                </p>
              )}
              {c.status === 'rejected' && c.reason && (
                <p className="text-xs text-red-600">Invalid: {c.reason}</p>
              )}

              {isChanging && (
                <div className="space-y-2 bg-slate-50 rounded p-3">
                  <label className="block text-sm">
                    <span className="text-slate-500">Correct type</span>
                    <select
                      value={changeType}
                      onChange={(e) => setChangeType(e.target.value)}
                      className="mt-1 w-full border rounded px-3 py-1.5 bg-white"
                    >
                      {types.map((t) => (
                        <option key={t} value={t}>{t}</option>
                      ))}
                    </select>
                  </label>
                  <label className="block text-sm">
                    <span className="text-slate-500">Values (JSON)</span>
                    <textarea
                      rows={4}
                      value={changeJson}
                      onChange={(e) => setChangeJson(e.target.value)}
                      className="mt-1 w-full border rounded px-3 py-1.5 font-mono text-xs"
                    />
                  </label>
                  {changeError && <p className="text-red-600 text-sm">{changeError}</p>}
                  <div className="flex gap-2">
                    <button
                      onClick={() => saveChange(c)}
                      disabled={busy || !changeType}
                      className="bg-teal-600 text-white text-sm px-3 py-1.5 rounded hover:bg-teal-700 disabled:opacity-50"
                    >
                      {busy ? 'Saving...' : 'Save as this type'}
                    </button>
                    <button
                      onClick={cancelChange}
                      className="border text-sm px-3 py-1.5 rounded hover:bg-slate-50"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}

              {canReview && open && !isChanging && !isEditing && (
                <div className="flex gap-2 pt-1 flex-wrap">
                  {(c.status === 'unverified' || c.status === 'needs_review') && (
                    <button
                      onClick={() => act(c, 'approve')}
                      disabled={busy || c.status === 'needs_review'}
                      title={c.status === 'needs_review' ? 'Fix the quote or change the fact first' : ''}
                      className="bg-teal-600 text-white text-sm px-3 py-1.5 rounded hover:bg-teal-700 disabled:opacity-50"
                    >
                      Approve
                    </button>
                  )}
                  {c.status === 'needs_amendment' && (
                    <button
                      onClick={() => act(c, 'accept-amendment')}
                      disabled={busy}
                      className="bg-violet-600 text-white text-sm px-3 py-1.5 rounded hover:bg-violet-700 disabled:opacity-50"
                    >
                      {proposalLabel(c)}
                    </button>
                  )}
                  <button
                    onClick={() => startChange(c)}
                    disabled={busy || types.length === 0}
                    className="border text-sm px-3 py-1.5 rounded hover:bg-slate-50 disabled:opacity-50"
                  >
                    Change type
                  </button>
                  <button
                    onClick={() => act(c, 'reject')}
                    disabled={busy}
                    className="border border-red-300 text-red-700 text-sm px-3 py-1.5 rounded hover:bg-red-50 disabled:opacity-50"
                  >
                    Reject
                  </button>
                  {(c.status === 'unverified' || c.status === 'needs_review') && c.entity_type !== 'Other' && (
                    <button
                      onClick={() => startEdit(c)}
                      className="border text-sm px-3 py-1.5 rounded hover:bg-slate-50"
                    >
                      Edit
                    </button>
                  )}
                </div>
              )}

              {canReview && isEditing && (
                <div className="flex gap-2 pt-1">
                  <button
                    onClick={() => saveEdit(c)}
                    disabled={saving}
                    className="bg-teal-600 text-white text-sm px-3 py-1.5 rounded hover:bg-teal-700 disabled:opacity-50"
                  >
                    {saving ? 'Saving...' : 'Save changes'}
                  </button>
                  <button
                    onClick={cancelEdit}
                    disabled={saving}
                    className="border text-sm px-3 py-1.5 rounded hover:bg-slate-50 disabled:opacity-50"
                  >
                    Cancel
                  </button>
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}