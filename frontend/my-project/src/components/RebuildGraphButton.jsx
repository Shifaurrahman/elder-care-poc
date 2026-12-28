import { useState } from 'react'
import { api } from '../api.js'

export default function RebuildGraphButton({ onDone }) {
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')

  async function run() {
    const ok = window.confirm(
      'Rebuild the knowledge graph from all approved facts? Existing graph data is kept. Missing hubs and items are added.'
    )
    if (!ok) return
    setBusy(true)
    setError('')
    setResult(null)
    try {
      const res = await api('/graph/backfill', { method: 'POST' })
      setResult(res)
      onDone?.()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="bg-white rounded-xl shadow p-4 space-y-3 max-w-2xl">
      <div className="flex justify-between items-center gap-3">
        <div>
          <h4 className="font-semibold text-sm">Rebuild graph</h4>
          <p className="text-xs text-slate-500">
            Writes approved facts to the knowledge graph and adds any missing hubs and items.
          </p>
        </div>
        <button
          onClick={run}
          disabled={busy}
          className="bg-slate-700 text-white text-sm px-3 py-1.5 rounded hover:bg-slate-800 disabled:opacity-50"
        >
          {busy ? 'Rebuilding...' : 'Rebuild graph'}
        </button>
      </div>

      {error && <p className="text-red-600 text-sm">{error}</p>}

      {result && (
        <div className="text-sm space-y-1">
          <p>
            Checked {result.checked}: {result.newly_written} newly written,{' '}
            {result.refreshed} refreshed, {result.failed.length} failed.
          </p>
          {result.failed.length > 0 && (
            <ul className="text-xs text-red-700 space-y-0.5">
              {result.failed.map((f) => (
                <li key={f.id}>
                  Fact #{f.id} ({f.entity_type}, {f.status}): {f.reason}
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}