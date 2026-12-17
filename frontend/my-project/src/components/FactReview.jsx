import { useEffect, useState, useCallback } from 'react'
import { api } from '../api.js'

const STATUS_STYLE = {
  unverified: 'bg-amber-100 text-amber-800',
  approved: 'bg-teal-100 text-teal-800',
  rejected: 'bg-red-100 text-red-700',
  needs_amendment: 'bg-violet-100 text-violet-800',
  written: 'bg-slate-200 text-slate-700',
}

const FILTERS = ['unverified', 'approved', 'rejected', 'needs_amendment', 'all']

export default function FactReview({ residentId, canReview }) {
  const [documents, setDocuments] = useState([])
  const [docId, setDocId] = useState('')
  const [candidates, setCandidates] = useState([])
  const [filter, setFilter] = useState('unverified')
  const [loading, setLoading] = useState(false)
  const [busyId, setBusyId] = useState(null)
  const [error, setError] = useState('')

  // Load the resident's documents for the dropdown
  useEffect(() => {
    api(`/residents/${residentId}/documents`)
      .then((docs) => {
        setDocuments(docs)
        setDocId((current) => current || (docs[0] ? String(docs[0].id) : ''))
      })
      .catch((err) => setError(err.message))
  }, [residentId])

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
  }, [loadCandidates])

  async function decide(candidate, action) {
    setBusyId(candidate.id)
    setError('')
    try {
      await api(`/candidates/${candidate.id}/${action}`, { method: 'POST' })
      await loadCandidates()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusyId(null)
    }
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
          onClick={loadCandidates}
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
              {f === 'all' ? 'All' : f.replace('_', ' ')}
              {f !== 'all' && counts[f] ? ` (${counts[f]})` : ''}
            </option>
          ))}
        </select>
      </div>

      {error && <p className="text-red-600 text-sm">{error}</p>}
      {loading && <p className="text-slate-500 text-sm">Loading facts...</p>}

      {!loading && docId && visible.length === 0 && (
        <p className="text-slate-500 text-sm">
          No facts in this view. Use Extract facts on a document first.
        </p>
      )}

      <div className="space-y-3">
        {visible.map((c) => (
          <div key={c.id} className="border rounded-lg p-4 space-y-2">
            <div className="flex justify-between items-center">
              <span className="font-medium">{c.entity_type}</span>
              <span className={`text-xs px-2 py-1 rounded ${STATUS_STYLE[c.status] || ''}`}>
                {c.status.replace('_', ' ')}
              </span>
            </div>

            <ul className="text-sm text-slate-700 space-y-0.5">
              {Object.entries(c.values).map(([key, value]) => (
                <li key={key}>
                  <span className="text-slate-500">{key}:</span> {String(value)}
                </li>
              ))}
            </ul>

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

            {c.status === 'needs_amendment' && (
              <p className="text-xs text-violet-700">
                Not in the ontology yet: {c.reason}. A care manager must approve an ontology change first.
              </p>
            )}
            {c.status === 'rejected' && c.reason && (
              <p className="text-xs text-red-600">Invalid: {c.reason}</p>
            )}

            {canReview && c.status === 'unverified' && (
              <div className="flex gap-2 pt-1">
                <button
                  onClick={() => decide(c, 'approve')}
                  disabled={busyId === c.id}
                  className="bg-teal-600 text-white text-sm px-3 py-1.5 rounded hover:bg-teal-700 disabled:opacity-50"
                >
                  Approve
                </button>
                <button
                  onClick={() => decide(c, 'reject')}
                  disabled={busyId === c.id}
                  className="border border-red-300 text-red-700 text-sm px-3 py-1.5 rounded hover:bg-red-50 disabled:opacity-50"
                >
                  Reject
                </button>
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}