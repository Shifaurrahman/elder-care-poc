import { useEffect, useState, useCallback } from 'react'
import { api } from '../api.js'

export default function DocumentList({ residentId, refreshKey, canExtract, onExtracted }) {
  const [docs, setDocs] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [openDoc, setOpenDoc] = useState(null)
  const [busyId, setBusyId] = useState(null)
  const [status, setStatus] = useState({}) // { [docId]: { ok, text } }

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const data = await api(`/residents/${residentId}/documents`)
      setDocs(data)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }, [residentId])

  useEffect(() => {
    setOpenDoc(null)
    load()
  }, [load, refreshKey])

  async function extract(doc) {
    setBusyId(doc.id)
    setStatus((s) => ({ ...s, [doc.id]: null }))
    try {
      const run = await api(`/documents/${doc.id}/extract`, { method: 'POST' })
      if (run.status === 'failed') {
        setStatus((s) => ({ ...s, [doc.id]: { ok: false, text: `Extraction failed: ${run.error}` } }))
      } else {
        setStatus((s) => ({
          ...s,
          [doc.id]: {
            ok: true,
            text: `Found ${run.candidates_found} fact(s), ${run.skipped_duplicates} already seen. Waiting for review.`,
          },
        }))
        onExtracted?.()
      }
    } catch (err) {
      setStatus((s) => ({ ...s, [doc.id]: { ok: false, text: err.message } }))
    } finally {
      setBusyId(null)
    }
  }

  if (loading) return <p className="text-slate-500">Loading documents...</p>
  if (error) return <p className="text-red-600">{error}</p>

  // Intake notes are hidden from this table only. FactReview loads its own list.
  const uploads = docs.filter((d) => d.source_kind !== 'intake')

  if (uploads.length === 0) return <p className="text-slate-500">No documents yet.</p>

  const messages = Object.entries(status).filter(([, v]) => v)

  return (
    <div className="space-y-4">
      <div className="bg-white rounded-xl shadow overflow-hidden">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-50 text-slate-600">
            <tr>
              <th className="px-4 py-3">File</th>
              <th className="px-4 py-3">Type</th>
              <th className="px-4 py-3">Uploaded</th>
              <th className="px-4 py-3"></th>
            </tr>
          </thead>
          <tbody>
            {uploads.map((d) => (
              <tr key={d.id} className="border-t">
                <td className="px-4 py-3 font-medium">{d.filename}</td>
                <td className="px-4 py-3 uppercase">{d.file_type}</td>
                <td className="px-4 py-3">{new Date(d.uploaded_at).toLocaleString()}</td>
                <td className="px-4 py-3 text-right space-x-4">
                  <button
                    onClick={() => setOpenDoc(d)}
                    className="text-teal-700 hover:underline"
                  >
                    View text
                  </button>
                  {canExtract && (
                    <button
                      onClick={() => extract(d)}
                      disabled={busyId === d.id}
                      className="text-slate-700 hover:underline disabled:opacity-50"
                    >
                      {busyId === d.id ? 'Extracting...' : 'Extract facts'}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {messages.map(([id, msg]) => {
        const doc = docs.find((d) => String(d.id) === id)
        return (
          <p key={id} className={`text-sm ${msg.ok ? 'text-teal-700' : 'text-red-600'}`}>
            {doc?.filename}: {msg.text}
          </p>
        )
      })}

      {openDoc && (
        <div className="bg-white rounded-xl shadow p-6 space-y-3">
          <div className="flex justify-between items-center">
            <h4 className="font-semibold">{openDoc.filename}</h4>
            <button
              onClick={() => setOpenDoc(null)}
              className="text-sm text-slate-500 hover:underline"
            >
              Close
            </button>
          </div>
          {openDoc.extracted_text ? (
            <pre className="whitespace-pre-wrap text-sm bg-slate-50 rounded p-4 max-h-96 overflow-auto">
              {openDoc.extracted_text}
            </pre>
          ) : (
            <p className="text-sm text-amber-700">No text was found in this file.</p>
          )}
        </div>
      )}
    </div>
  )
}