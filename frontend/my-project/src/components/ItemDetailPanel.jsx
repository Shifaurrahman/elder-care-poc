import { useEffect, useState } from 'react'
import { api } from '../api.js'

function fmt(iso) {
  return iso ? iso.slice(0, 16).replace('T', ' ') : '-'
}

export default function ItemDetailPanel({ residentId, node }) {
  const [detail, setDetail] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    setDetail(null)
    setError('')
    if (!node || node.data?.kind !== 'Item') return
    setLoading(true)
    const qs = `hub=${encodeURIComponent(node.data.hub)}&key=${encodeURIComponent(node.data.key)}`
    api(`/residents/${residentId}/graph/item?${qs}`)
      .then(setDetail)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false))
  }, [residentId, node])

  if (!node) {
    return <p className="text-sm text-slate-500">Click a node to see its details.</p>
  }
  if (node.data?.kind !== 'Item') {
    return (
      <p className="text-sm text-slate-500">
        {node.data?.kind} selected. Click an item (for example a medicine or hobby) to see its current value and history.
      </p>
    )
  }
  if (loading) return <p className="text-sm text-slate-500">Loading details...</p>
  if (error) return <p className="text-sm text-red-600">{error}</p>
  if (!detail) return null

  return (
    <div className="space-y-4 text-sm">
      <div>
        <div className="text-xs text-slate-500 uppercase">{detail.hub}</div>
        <div className="text-lg font-semibold">{detail.name}</div>
      </div>

      <section>
        <h4 className="font-medium mb-2">Current</h4>
        {detail.current.length === 0 && <p className="text-slate-500">No current value.</p>}
        <ul className="space-y-2">
          {detail.current.map((f) => (
            <li key={f.id} className="border-l-4 border-teal-500 pl-3">
              <div className="font-medium">{f.value}</div>
              <div className="text-xs text-slate-500">
                From {fmt(f.valid_from)} · fact #{f.id}
                {f.document_id != null ? ` · document ${f.document_id}` : ''}
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section>
        <h4 className="font-medium mb-2">History</h4>
        <ul className="space-y-2">
          {detail.history.map((f) => (
            <li key={f.id} className={`pl-3 border-l-4 ${f.valid_to ? 'border-slate-300 text-slate-500' : 'border-teal-500'}`}>
              <div>{f.value}</div>
              <div className="text-xs">
                {fmt(f.valid_from)} → {f.valid_to ? fmt(f.valid_to) : 'current'}
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}