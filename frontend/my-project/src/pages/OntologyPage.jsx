import { useEffect, useState, useCallback } from 'react'
import { api } from '../api.js'
import AmendmentCard from '../components/AmendmentCard.jsx'

const FILTERS = ['pending', 'approved', 'rejected', 'all']

export default function OntologyPage({ permissions }) {
  const [active, setActive] = useState(null)
  const [versions, setVersions] = useState([])
  const [amendments, setAmendments] = useState([])
  const [filter, setFilter] = useState('pending')
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')
  const [error, setError] = useState('')
  const [docIds, setDocIds] = useState('')
  const [reprocessRuns, setReprocessRuns] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const [act, vers, amends] = await Promise.all([
        api('/ontology/active'),
        api('/ontology/versions'),
        api('/ontology/amendments'),
      ])
      setActive(act)
      setVersions(vers)
      setAmendments(amends)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  function done(text) {
    setMessage(text)
    setError('')
    load()
  }

  function fail(text) {
    setError(text)
    setMessage('')
  }

  async function propose() {
    setBusy(true)
    try {
      const rows = await api('/ontology/amendments/propose', { method: 'POST' })
      done(rows.length ? `${rows.length} proposal(s) updated from extraction.` : 'No new types found in extracted facts.')
    } catch (err) {
      fail(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function activate(version) {
    setBusy(true)
    try {
      const res = await api(`/ontology/versions/${version}/activate`, { method: 'POST' })
      done(`Version ${version} is now active. ${res.updated_facts} waiting fact(s) moved to it. Nurses still approve them.`)
    } catch (err) {
      fail(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function applyWaiting() {
    setBusy(true)
    try {
      const res = await api('/ontology/apply-waiting', { method: 'POST' })
      done(`${res.updated_facts} waiting fact(s) moved to version ${res.active}. Nurses still approve them.`)
    } catch (err) {
      fail(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function reprocess() {
    const ids = docIds
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean)
      .map(Number)
    if (ids.length === 0 || ids.some((n) => Number.isNaN(n))) {
      fail('Enter document ids separated by commas, for example 1, 2')
      return
    }
    setBusy(true)
    try {
      const runs = await api('/ontology/reprocess', {
        method: 'POST',
        body: JSON.stringify({ document_ids: ids }),
      })
      setReprocessRuns(runs)
      done('Reprocessing finished. New candidates are waiting for review.')
    } catch (err) {
      fail(err.message)
    } finally {
      setBusy(false)
    }
  }

  const visible = filter === 'all' ? amendments : amendments.filter((a) => a.status === filter)

  if (loading && !active) return <main className="flex-1 p-8 text-slate-500">Loading ontology...</main>

  return (
    <main className="flex-1 p-8 space-y-6">
      <div className="flex justify-between items-start gap-4">
        <div>
          <h2 className="text-2xl font-bold">Ontology and amendments</h2>
          <p className="text-sm text-slate-500">
            New types found during extraction are proposed here. A care manager approves them, and
            approval creates a new ontology version.
          </p>
        </div>
        {permissions.propose_amendment && (
          <button
            onClick={propose}
            disabled={busy}
            className="bg-teal-600 text-white px-4 py-2 rounded hover:bg-teal-700 disabled:opacity-50"
          >
            Propose from extraction
          </button>
        )}
      </div>

      {message && <p className="text-teal-700 text-sm">{message}</p>}
      {error && <p className="text-red-600 text-sm">{error}</p>}

      {/* Active version */}
      <section className="bg-white rounded-xl shadow p-5 space-y-2">
        <h3 className="font-semibold">Active version</h3>
        <p className="text-sm">
          <span className="text-slate-500">Version:</span>{' '}
          <span className="font-medium">{active?.version}</span>
          <span className="text-slate-500"> · Status: </span>
          {active?.status}
        </p>
        <p className="text-xs text-slate-500">
          Types: {active?.entityTypes?.join(', ')}
        </p>

        {permissions.activate_ontology && (
          <button
            onClick={applyWaiting}
            disabled={busy}
            className="border text-sm px-3 py-1.5 rounded hover:bg-slate-50 disabled:opacity-50"
          >
            Apply to waiting facts
          </button>
        )}
      </section>

      {/* Versions */}
      <section className="bg-white rounded-xl shadow overflow-hidden">
        <h3 className="font-semibold px-5 py-3 border-b">Versions</h3>
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-slate-600">
            <tr>
              <th className="px-4 py-2">Version</th>
              <th className="px-4 py-2">Status</th>
              <th className="px-4 py-2">File</th>
              <th className="px-4 py-2"></th>
            </tr>
          </thead>
          <tbody>
            {versions.map((v) => (
              <tr key={v.version} className="border-t">
                <td className="px-4 py-2 font-medium">{v.version}</td>
                <td className="px-4 py-2">{v.status}</td>
                <td className="px-4 py-2 text-slate-500">{v.file_name}</td>
                <td className="px-4 py-2 text-right">
                  {v.active && <span className="text-xs bg-teal-100 text-teal-800 px-2 py-1 rounded">Active</span>}
                  {!v.active && v.status === 'approved' && permissions.activate_ontology && (
                    <button
                      onClick={() => activate(v.version)}
                      disabled={busy}
                      className="border text-sm px-3 py-1 rounded hover:bg-slate-50 disabled:opacity-50"
                    >
                      Activate
                    </button>
                  )}
                </td>
              </tr>
            ))}
            {versions.length === 0 && (
              <tr><td className="px-4 py-3 text-slate-500" colSpan={4}>No versions yet.</td></tr>
            )}
          </tbody>
        </table>
      </section>

      {/* Amendments */}
      <section className="space-y-3">
        <div className="flex justify-between items-center">
          <h3 className="font-semibold">Proposals</h3>
          <select
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="border rounded px-3 py-2 bg-white text-sm"
          >
            {FILTERS.map((f) => (
              <option key={f} value={f}>{f === 'all' ? 'All' : f}</option>
            ))}
          </select>
        </div>

        {visible.length === 0 && <p className="text-sm text-slate-500">No proposals in this view.</p>}

        <div className="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
          {visible.map((a) => (
            <AmendmentCard
              key={a.id}
              a={a}
              perms={permissions}
              typeRules={active?.typeRules || []}
              fieldTypes={(active?.valueVocabulary || []).map((v) => v.term)}
              onDone={done}
              onError={fail}
            />
          ))}
        </div>
      </section>

      {/* Reprocess */}
      {permissions.reprocess_documents && (
        <section className="bg-white rounded-xl shadow p-5 space-y-3 max-w-2xl">
          <h3 className="font-semibold">Reprocess documents</h3>
          <p className="text-sm text-slate-500">
            Run extraction again on chosen documents using the active version. Approved facts are not changed.
          </p>
          <div className="flex gap-3">
            <input
              value={docIds}
              onChange={(e) => setDocIds(e.target.value)}
              placeholder="Document ids, for example 1, 2"
              className="flex-1 border rounded px-3 py-2 text-sm"
            />
            <button
              onClick={reprocess}
              disabled={busy}
              className="bg-slate-700 text-white px-4 py-2 rounded hover:bg-slate-800 disabled:opacity-50"
            >
              Reprocess
            </button>
          </div>

          {reprocessRuns && (
            <table className="w-full text-left text-sm">
              <thead className="text-slate-600">
                <tr>
                  <th className="py-1">Document</th>
                  <th className="py-1">Status</th>
                  <th className="py-1">New facts</th>
                  <th className="py-1">Skipped</th>
                </tr>
              </thead>
              <tbody>
                {reprocessRuns.map((r) => (
                  <tr key={r.run_id} className="border-t">
                    <td className="py-1">{r.document_id}</td>
                    <td className="py-1">{r.status}{r.error ? `: ${r.error}` : ''}</td>
                    <td className="py-1">{r.candidates_found}</td>
                    <td className="py-1">{r.skipped_duplicates}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}
    </main>
  )
}