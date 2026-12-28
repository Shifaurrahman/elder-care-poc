import { useEffect, useState } from 'react'
import { api } from '../api.js'

function fmt(iso) {
  return iso ? iso.slice(0, 10) : '-'
}

export default function HistoryByItem({ residentId, refreshKey }) {
  const [groups, setGroups] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!residentId) return
    setLoading(true)
    setError('')
    api(`/residents/${residentId}/graph/history-by-item`)
      .then(setGroups)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false))
  }, [residentId, refreshKey])

  if (loading) return <p className="text-slate-500 text-sm">Loading history...</p>
  if (error) return <p className="text-red-600 text-sm">{error}</p>
  if (groups.length === 0) {
    return <p className="text-slate-500 text-sm">No history in the graph yet.</p>
  }

  return (
    <div className="space-y-4">
      {groups.map((g) => (
        <section key={`${g.hub}-${g.key}`} className="bg-white rounded-xl shadow p-5">
          <div className="text-xs uppercase tracking-wide text-slate-500">{g.hub}</div>
          <h3 className="font-semibold text-lg mb-3">{g.name}</h3>

          <ol className="border-l-2 border-slate-200 ml-2 space-y-4">
            {g.facts.map((f) => (
              <li key={f.id} className="relative ml-4">
                <span
                  className={`absolute -left-[22px] top-1.5 w-3 h-3 rounded-full ${
                    f.valid_to ? 'bg-slate-400' : 'bg-teal-600'
                  }`}
                />
                <div className="text-sm font-medium">
                  {f.value}
                  {f.frequency ? ` · ${f.frequency}` : ''}
                </div>
                <div className="text-xs text-slate-500">
                  {fmt(f.valid_from)} → {f.valid_to ? fmt(f.valid_to) : 'current'} · fact #{f.id}
                </div>
              </li>
            ))}
          </ol>
        </section>
      ))}
    </div>
  )
}