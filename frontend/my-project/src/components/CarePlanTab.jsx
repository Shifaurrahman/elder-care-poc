import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'
import CarePlanView from './CarePlanView.jsx'

const PLAN_STATUS = {
  draft: 'Draft, not approved',
  approved: 'Approved',
  superseded: 'Replaced by a newer plan',
}

const PILL = {
  draft: 'bg-amber-100 text-amber-800',
  approved: 'bg-teal-100 text-teal-800',
  superseded: 'bg-slate-200 text-slate-600',
}

export default function CarePlanTab({ residentId, permissions = {} }) {
  const [categories, setCategories] = useState([])
  const [plans, setPlans] = useState([])
  const [active, setActive] = useState(null)
  const [busy, setBusy] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  const canGenerate = !!permissions.generate_care_plan

  const titleFor = (key) => categories.find((c) => c.category === key)?.title || key

  const loadCategories = useCallback(async () => {
    try {
      setCategories(await api('/careplan/categories'))
    } catch (err) {
      setError(err.message)
    }
  }, [])

  const loadPlans = useCallback(async () => {
    if (!residentId) return
    setLoading(true)
    try {
      setPlans(await api(`/careplan/residents/${residentId}/plans`))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [residentId])

  const openPlan = useCallback(async (id) => {
    setError('')
    try {
      setActive(await api(`/careplan/plans/${id}`))
    } catch (err) {
      setError(err.message)
    }
  }, [])

  useEffect(() => {
    loadCategories()
  }, [loadCategories])

  useEffect(() => {
    setActive(null)
    setNotice('')
    loadPlans()
  }, [residentId, loadPlans])

  // Success message clears itself after 5 seconds
  useEffect(() => {
    if (!notice) return
    const t = setTimeout(() => setNotice(''), 5000)
    return () => clearTimeout(t)
  }, [notice])

  async function reloadAfterChange() {
    await loadPlans()
    if (active) await openPlan(active.id)
  }

  async function generate(cat) {
    setBusy(cat.category)
    setError('')
    setNotice('')
    try {
      const plan = await api('/careplan/generate', {
        method: 'POST',
        body: JSON.stringify({ resident_id: residentId, category: cat.category }),
      })
      setActive(plan)
      setNotice(`${cat.title} draft v${plan.version_no} created. Check every point before approval.`)
      await loadPlans()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy('')
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h3 className="text-lg font-semibold">Care plan</h3>
        <p className="text-sm text-slate-500">
          Drafts are built only from approved facts in the knowledge graph. Every point shows its source.
          Nothing is final until a manager approves it.
        </p>
      </div>

      {canGenerate ? (
        categories.length > 0 ? (
          <div className="flex flex-wrap gap-2">
            {categories.map((cat) => (
              <button
                key={cat.category}
                onClick={() => generate(cat)}
                disabled={!!busy}
                className="bg-teal-600 text-white text-sm px-3 py-1.5 rounded hover:bg-teal-700 disabled:opacity-50"
              >
                {busy === cat.category ? 'Generating...' : `Generate ${cat.title}`}
              </button>
            ))}
          </div>
        ) : (
          <p className="text-sm text-slate-500">
            No care plan category is approved yet. The manager needs to sync and approve one in Care plan skills.
          </p>
        )
      ) : (
        <p className="text-sm text-slate-500">Your role can view care plans but cannot generate them.</p>
      )}

      {error && <p className="text-sm text-red-600">{error}</p>}
      {notice && <p className="text-sm text-teal-700">{notice}</p>}
      {loading && <p className="text-sm text-slate-500">Loading plans...</p>}

      {!loading && plans.length === 0 && (
        <p className="text-sm text-slate-500">No care plans yet for this resident.</p>
      )}

      {plans.length > 0 && (
        <ul className="bg-white rounded-xl shadow divide-y">
          {plans.map((p) => (
            <li key={p.id} className="flex justify-between items-center p-3 text-sm gap-3">
              <span>{titleFor(p.category)} · version {p.version_no}</span>
              <div className="flex items-center gap-3">
                <span className={`text-xs px-2 py-1 rounded ${PILL[p.status] || ''}`}>
                  {PLAN_STATUS[p.status] || p.status}
                </span>
                <button
                  onClick={() => openPlan(p.id)}
                  className="text-xs border rounded px-2 py-1 hover:bg-slate-50"
                >
                  Open
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      {active && (
        <CarePlanView
          plan={active}
          permissions={permissions}
          onChanged={reloadAfterChange}
          onError={setError}
        />
      )}
    </div>
  )
}