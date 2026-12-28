import { useEffect, useState, useCallback } from 'react'
import { api } from '../api.js'
import GraphView from '../components/GraphView.jsx'
import RebuildGraphButton from '../components/RebuildGraphButton.jsx'
import HistoryByItem from '../components/HistoryByItem.jsx'

const MODES = [
  { key: 'current', label: 'Current' },
  { key: 'history', label: 'History' },
  { key: 'asof', label: 'As of date' },
]

function groupByPredicate(rows) {
  return rows.reduce((acc, r) => {
    (acc[r.predicate] ||= []).push(r)
    return acc
  }, {})
}

export default function KnowledgeGraphPage({ residents, permissions }) {
  const [residentId, setResidentId] = useState(residents[0]?.id ?? '')
  const [mode, setMode] = useState('current')
  const [view, setView] = useState('list')
  const [asOf, setAsOf] = useState(new Date().toISOString().slice(0, 10))
  const [rows, setRows] = useState([])
  const [neo4jOk, setNeo4jOk] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [refreshKey, setRefreshKey] = useState(0)

  useEffect(() => {
    api('/graph/status')
      .then((d) => setNeo4jOk(d.neo4j_connected))
      .catch(() => setNeo4jOk(false))
  }, [])

  const load = useCallback(async () => {
    if (!residentId) return
    if (mode === 'history') {
      setRows([])
      return
    }
    setLoading(true)
    setError('')
    try {
      let data
      if (mode === 'current') data = await api(`/residents/${residentId}/graph/current`)
      else data = await api(`/residents/${residentId}/graph/as-of?date=${asOf}T23:59:59%2B00:00`)
      setRows(data)
    } catch (err) {
      setError(err.message)
      setRows([])
    } finally {
      setLoading(false)
    }
  }, [residentId, mode, asOf, refreshKey])

  useEffect(() => {
    load()
  }, [load])

  const groups = groupByPredicate(rows)

  return (
    <main className="flex-1 p-8 space-y-6">
      <div>
        <h2 className="text-2xl font-bold">Knowledge graph</h2>
        <p className="text-sm text-slate-500">
          Approved facts only. Read only. Facts are closed, not deleted, when they change.
        </p>
        {neo4jOk === false && (
          <p className="text-sm text-red-600 mt-2">Neo4j is not reachable. Showing no graph data.</p>
        )}
      </div>

      <div className="flex flex-wrap gap-3 items-end">
        <label className="text-sm">
          <span className="block text-slate-500">Resident</span>
          <select
            value={residentId}
            onChange={(e) => setResidentId(Number(e.target.value))}
            className="border rounded px-3 py-2 bg-white"
          >
            {residents.map((r) => (
              <option key={r.id} value={r.id}>{r.full_name}</option>
            ))}
          </select>
        </label>

        <div className="flex border rounded overflow-hidden">
          {MODES.map((m) => (
            <button
              key={m.key}
              onClick={() => setMode(m.key)}
              className={`px-4 py-2 text-sm ${mode === m.key ? 'bg-teal-600 text-white' : 'bg-white hover:bg-slate-50'}`}
            >
              {m.label}
            </button>
          ))}
        </div>

        {mode === 'asof' && (
          <label className="text-sm">
            <span className="block text-slate-500">Date</span>
            <input
              type="date"
              value={asOf}
              onChange={(e) => setAsOf(e.target.value)}
              className="border rounded px-3 py-2"
            />
          </label>
        )}
      </div>

      <div className="flex border rounded overflow-hidden w-fit">
        {['list', 'graph'].map((v) => (
          <button
            key={v}
            onClick={() => setView(v)}
            className={`px-4 py-2 text-sm ${view === v ? 'bg-slate-800 text-white' : 'bg-white hover:bg-slate-50'}`}
          >
            {v === 'list' ? 'List' : 'Graph'}
          </button>
        ))}
      </div>

      {permissions?.rebuild_graph && (
        <RebuildGraphButton onDone={() => setRefreshKey((k) => k + 1)} />
      )}

      {view === 'graph' && <GraphView key={refreshKey} residentId={residentId} />}

      {view === 'list' && mode === 'history' && (
        <HistoryByItem residentId={residentId} refreshKey={refreshKey} />
      )}

      {view === 'list' && mode !== 'history' && (
        <>
          {error && <p className="text-red-600 text-sm">{error}</p>}
          {loading && <p className="text-slate-500 text-sm">Loading...</p>}

          {!loading && rows.length === 0 && !error && (
            <p className="text-slate-500 text-sm">No approved facts in the graph for this view.</p>
          )}

          <div className="space-y-4">
            {Object.entries(groups).map(([predicate, items]) => (
              <section key={predicate} className="bg-white rounded-xl shadow p-5">
                <h3 className="font-semibold mb-3">{predicate}</h3>
                <ul className="space-y-3">
                  {items.map((r) => (
                    <li key={r.id} className="text-sm border-l-4 pl-3 border-teal-500">
                      <div className="font-medium">{r.value}</div>
                      <div className="text-xs text-slate-500">
                        From {r.valid_from?.slice(0, 10) ?? '-'}
                        {r.valid_to ? ` to ${r.valid_to.slice(0, 10)}` : ' (current)'}
                        {' · '}fact #{r.id}
                      </div>
                    </li>
                  ))}
                </ul>
              </section>
            ))}
          </div>
        </>
      )}
    </main>
  )
}