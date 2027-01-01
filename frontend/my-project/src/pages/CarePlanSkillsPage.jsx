import { useCallback, useEffect, useState } from 'react'
import { api } from '../api.js'

const STATUS_STYLE = {
  approved: 'bg-teal-100 text-teal-800',
  draft: 'bg-amber-100 text-amber-800',
  invalid: 'bg-red-100 text-red-700',
  superseded: 'bg-slate-200 text-slate-600',
}

const STATUS_TEXT = {
  approved: 'Approved (in use)',
  draft: 'Draft, waiting for approval',
  invalid: 'Invalid, cannot be approved',
  superseded: 'Replaced by a newer approved version',
}

export default function CarePlanSkillsPage({ permissions = {} }) {
  const canManage = !!permissions.manage_skills

  const [versions, setVersions] = useState([])
  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  // Which version's content is open, and the loaded content by version id
  const [openId, setOpenId] = useState(null)
  const [contents, setContents] = useState({})
  const [contentLoading, setContentLoading] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      setVersions(await api('/careplan/skills'))
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  // Success and error messages clear themselves after 5 seconds
  useEffect(() => {
    if (!notice && !error) return
    const t = setTimeout(() => {
      setNotice('')
      setError('')
    }, 5000)
    return () => clearTimeout(t)
  }, [notice, error])

  async function toggleContent(v) {
    if (openId === v.id) {
      setOpenId(null)
      return
    }
    setOpenId(v.id)
    if (contents[v.id]) return
    setContentLoading(v.id)
    try {
      const detail = await api(`/careplan/skills/${v.id}`)
      setContents((prev) => ({ ...prev, [v.id]: detail.content }))
    } catch (err) {
      setError(err.message)
    } finally {
      setContentLoading(null)
    }
  }

  async function sync() {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      const res = await api('/careplan/skills/sync', { method: 'POST' })
      const parts = []
      if (res.created.length) parts.push(`${res.created.length} new draft(s)`)
      if (res.invalid.length) parts.push(`${res.invalid.length} invalid`)
      if (res.unchanged.length) parts.push(`${res.unchanged.length} unchanged`)
      setNotice(`Sync done: ${parts.join(', ') || 'nothing to do'}.`)
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function approve(v) {
    const ok = window.confirm(
      `Approve ${v.category} version ${v.version_label ?? ''}? ` +
        'New care plans will use this version. The current approved version is kept for history, ' +
        'and existing care plans keep the version they were made with.'
    )
    if (!ok) return
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await api(`/careplan/skills/${v.id}/approve`, { method: 'POST' })
      setNotice(`${v.category} version ${v.version_label ?? ''} approved.`)
      await load()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const byCategory = versions.reduce((acc, v) => {
    ;(acc[v.category] ||= []).push(v)
    return acc
  }, {})

  return (
    <main className="flex-1 p-8 space-y-6 max-w-4xl">
      <div className="flex justify-between items-start gap-4">
        <div>
          <h2 className="text-2xl font-bold">Care plan skills</h2>
          <p className="text-sm text-slate-500">
            These rules tell the care plan generator what to include. Skill files are edited in{' '}
            <code>care_plan_templates/categories/</code>. A changed file appears here as a draft.
            Only an approved version is used to write care plans.
          </p>
        </div>
        {canManage && (
          <button
            onClick={sync}
            disabled={busy}
            className="bg-teal-600 text-white text-sm px-4 py-2 rounded hover:bg-teal-700 disabled:opacity-50 whitespace-nowrap"
          >
            {busy ? 'Working...' : 'Sync from files'}
          </button>
        )}
      </div>

      {!canManage && (
        <p className="text-sm text-amber-700">
          You can read the skill rules. Only the care manager can sync or approve them.
        </p>
      )}

      {loading && versions.length === 0 && (
        <p className="text-sm text-slate-500">Loading...</p>
      )}

      {!loading && versions.length === 0 && (
        <p className="text-sm text-slate-500">
          No skills synced yet. Click "Sync from files" after the template files are in place.
        </p>
      )}

      {Object.entries(byCategory).map(([category, rows]) => (
        <section key={category} className="bg-white rounded-xl shadow p-5 space-y-3">
          <h3 className="font-semibold capitalize">{category}</h3>

          <ul className="space-y-3">
            {rows.map((v) => {
              const isOpen = openId === v.id
              return (
                <li key={v.id} className="border rounded-lg p-3 space-y-2">
                  <div className="flex justify-between items-center gap-3">
                    <div className="text-sm">
                      <span className="font-medium">Version {v.version_label ?? 'missing'}</span>
                      <span className="text-slate-500"> · #{v.id} · file {v.content_hash}</span>
                    </div>
                    <span className={`text-xs px-2 py-1 rounded ${STATUS_STYLE[v.status] || ''}`}>
                      {STATUS_TEXT[v.status] || v.status}
                    </span>
                  </div>

                  {v.validation_errors && (
                    <div className="text-xs bg-red-50 border border-red-200 rounded p-2 text-red-800">
                      <p className="font-medium">Fix these in the file, then sync again:</p>
                      <p>{v.validation_errors}</p>
                    </div>
                  )}

                  {v.status === 'approved' && v.approved_at && (
                    <p className="text-xs text-slate-500">
                      Approved {new Date(v.approved_at).toLocaleString()}
                    </p>
                  )}

                  <div className="flex gap-2">
                    <button
                      onClick={() => toggleContent(v)}
                      className="border text-xs px-3 py-1.5 rounded hover:bg-slate-50"
                    >
                      {isOpen ? 'Hide rules' : 'View rules'}
                    </button>

                    {canManage && v.status === 'draft' && (
                      <button
                        onClick={() => approve(v)}
                        disabled={busy}
                        className="bg-violet-600 text-white text-xs px-3 py-1.5 rounded hover:bg-violet-700 disabled:opacity-50"
                      >
                        Approve this version
                      </button>
                    )}
                  </div>

                  {isOpen && (
                    <div className="space-y-1">
                      {contentLoading === v.id && (
                        <p className="text-xs text-slate-500">Loading rules...</p>
                      )}
                      {contents[v.id] && (
                        <pre className="whitespace-pre-wrap text-xs bg-slate-50 border rounded p-3 max-h-96 overflow-auto font-mono">
                          {contents[v.id]}
                        </pre>
                      )}
                    </div>
                  )}
                </li>
              )
            })}
          </ul>
        </section>
      ))}

      {/* Toast: fixed to the screen, does not push the page down */}
      {(error || notice) && (
        <div
          role="status"
          className={`fixed bottom-6 right-6 z-50 max-w-sm rounded-lg shadow-lg px-4 py-3 text-sm text-white ${
            error ? 'bg-red-600' : 'bg-teal-600'
          }`}
        >
          <div className="flex items-start gap-3">
            <p className="flex-1">{error || notice}</p>
            <button
              onClick={() => {
                setError('')
                setNotice('')
              }}
              className="text-white/80 hover:text-white"
              aria-label="Close"
            >
              ×
            </button>
          </div>
        </div>
      )}
    </main>
  )
}