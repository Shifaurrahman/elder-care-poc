import { useEffect, useState } from 'react'
import { ReactFlow, Background, Controls } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { api } from '../api.js'
import ItemDetailPanel from './ItemDetailPanel.jsx'

const KIND_STYLE = {
  Resident: { background: '#0f766e', color: 'white', width: 180 },
  Hub: { background: '#7c3aed', color: 'white', width: 160 },
  Item: { background: '#fef3c7', color: '#78350f', width: 200, border: '1px solid #d97706' },
}

function buildPositions(nodes, edges) {
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]))
  const resident = nodes.find((n) => n.kind === 'Resident')
  const hubs = nodes.filter((n) => n.kind === 'Hub')
  const CX = 400
  const CY = 300
  const RING = 240
  const ITEM_RADIUS = 180
  const positions = {}

  if (resident) positions[resident.id] = { x: CX, y: CY }

  hubs.forEach((hub, i) => {
    const angle = (2 * Math.PI * i) / Math.max(hubs.length, 1) - Math.PI / 2
    const hx = CX + RING * Math.cos(angle)
    const hy = CY + RING * Math.sin(angle)
    positions[hub.id] = { x: hx, y: hy }

    const items = edges
      .filter((e) => e.source === hub.id && e.label === 'HAS_ITEM')
      .map((e) => byId[e.target])
      .filter(Boolean)

    const spread = Math.PI / 2.5
    items.forEach((item, j) => {
      const offset = items.length === 1 ? 0 : -spread / 2 + (spread * j) / (items.length - 1)
      const a = angle + offset
      positions[item.id] = {
        x: hx + ITEM_RADIUS * Math.cos(a),
        y: hy + ITEM_RADIUS * Math.sin(a),
      }
    })
  })

  return positions
}

export default function GraphView({ residentId }) {
  const [flow, setFlow] = useState({ nodes: [], edges: [] })
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [selected, setSelected] = useState(null)

  useEffect(() => {
    if (!residentId) return
    setLoading(true)
    api(`/residents/${residentId}/graph/network`)
      .then((data) => {
        setError('')
        const positions = buildPositions(data.nodes, data.edges)
        setFlow({
          nodes: data.nodes.map((n) => ({
            id: n.id,
            position: positions[n.id] || { x: 0, y: 0 },
            data: { label: n.label, kind: n.kind, hub: n.hub, key: n.key },
            style: {
              ...KIND_STYLE[n.kind],
              borderRadius: 10,
              padding: 8,
              fontSize: 12,
              textAlign: 'center',
              cursor: n.kind === 'Item' ? 'pointer' : 'default',
            },
          })),
          edges: data.edges.map((e) => ({
            id: e.id,
            source: e.source,
            target: e.target,
            label: e.label,
            style: { stroke: '#94a3b8' },
            labelStyle: { fontSize: 10, fill: '#475569' },
          })),
        })
      })
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false))
  }, [residentId])

  if (error) return <p className="text-red-600 text-sm">{error}</p>
  if (loading) return <p className="text-slate-500 text-sm">Loading graph...</p>
  if (flow.nodes.length === 0) {
    return <p className="text-slate-500 text-sm">No graph data for this resident yet.</p>
  }

  return (
    <div className="space-y-2">
      <div className="flex gap-4 text-xs text-slate-600">
        <span><span className="inline-block w-3 h-3 rounded bg-teal-700 mr-1" />Resident</span>
        <span><span className="inline-block w-3 h-3 rounded bg-violet-600 mr-1" />Hub (type)</span>
        <span><span className="inline-block w-3 h-3 rounded bg-amber-100 border border-amber-600 mr-1" />Item</span>
      </div>
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-4">
        <div style={{ height: 560 }} className="bg-white rounded-xl shadow xl:col-span-2">
          <ReactFlow
            nodes={flow.nodes}
            edges={flow.edges}
            fitView
            onNodeClick={(_, node) => setSelected(node)}
          >
            <Background />
            <Controls />
          </ReactFlow>
        </div>
        <div className="bg-white rounded-xl shadow p-4 overflow-y-auto" style={{ maxHeight: 560 }}>
          <ItemDetailPanel residentId={residentId} node={selected} />
        </div>
      </div>
    </div>
  )
}