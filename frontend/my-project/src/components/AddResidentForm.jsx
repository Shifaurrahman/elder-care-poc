import { useState } from 'react'
import { api } from '../api.js'

const EMPTY = { full_name: '', date_of_birth: '', room: '', medical_notes: '' }
const MAX_NOTES = 5000

function today() {
  return new Date().toISOString().slice(0, 10)
}

function validate(v) {
  const e = {}
  if (!v.full_name.trim()) e.full_name = 'Full name is required.'
  if (!v.date_of_birth) e.date_of_birth = 'Date of birth is required.'
  else if (v.date_of_birth > today()) e.date_of_birth = 'Date of birth cannot be in the future.'
  if (v.medical_notes.length > MAX_NOTES) e.medical_notes = `Notes are too long (max ${MAX_NOTES} characters).`
  return e
}

function FieldError({ msg }) {
  return msg ? <p className="text-xs text-red-600 mt-1">{msg}</p> : null
}

export default function AddResidentForm({ canCreate, canExtract, onCreated, onExtracted, onCancel }) {
  const [values, setValues] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)

  function set(name, value) {
    setValues((v) => ({ ...v, [name]: value }))
    setErrors((e) => ({ ...e, [name]: undefined }))
  }

  async function submit(e) {
    e.preventDefault()
    setServerError('')
    setResult(null)
    const found = validate(values)
    setErrors(found)
    if (Object.keys(found).length) return

    setBusy(true)
    try {
      const body = {
        full_name: values.full_name.trim(),
        date_of_birth: values.date_of_birth,
        room: values.room.trim() || null,
        medical_notes: values.medical_notes.trim() || null,
      }
      const res = await api('/residents/intake', { method: 'POST', body: JSON.stringify(body) })
      setResult({ resident_id: res.resident_id, full_name: res.full_name, extraction: res.extraction })
      setValues(EMPTY)
      onCreated?.({ id: res.resident_id, full_name: res.full_name })
      if (res.extraction?.status === 'completed') onExtracted?.()
    } catch (err) {
      // Entered values are kept, so the user can correct and resubmit
      setServerError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function retry() {
    if (!result) return
    setBusy(true)
    setServerError('')
    try {
      const ex = await api(`/residents/${result.resident_id}/intake/extract`, { method: 'POST' })
      setResult((r) => ({ ...r, extraction: ex }))
      if (ex.status === 'completed') onExtracted?.()
    } catch (err) {
      setServerError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const inputCls = 'mt-1 w-full border rounded px-3 py-2 text-sm'

  return (
    <div className="bg-white rounded-xl shadow p-6 space-y-4 max-w-2xl">
      <div>
        <h3 className="text-lg font-semibold">Add resident</h3>
        <p className="text-sm text-slate-500">
          Name and date of birth are required. Medical notes are optional. Facts found in the notes
          go to Fact review for approval. Nothing is approved automatically.
        </p>
        {!canCreate && (
          <p className="text-sm text-amber-700 mt-2">Your role cannot add residents.</p>
        )}
      </div>

      <form onSubmit={submit} className="space-y-3" noValidate>
        <label className="block text-sm">
          <span className="text-slate-600">Full name *</span>
          <input className={inputCls} value={values.full_name}
            onChange={(e) => set('full_name', e.target.value)} />
          <FieldError msg={errors.full_name} />
        </label>

        <label className="block text-sm">
          <span className="text-slate-600">Date of birth *</span>
          <input type="date" max={today()} className={inputCls} value={values.date_of_birth}
            onChange={(e) => set('date_of_birth', e.target.value)} />
          <FieldError msg={errors.date_of_birth} />
        </label>

        <label className="block text-sm">
          <span className="text-slate-600">Room</span>
          <input className={inputCls} value={values.room}
            onChange={(e) => set('room', e.target.value)} />
        </label>

        <label className="block text-sm">
          <span className="text-slate-600">Medical notes</span>
          <textarea rows={5} className={inputCls} value={values.medical_notes}
            onChange={(e) => set('medical_notes', e.target.value)} />
          <p className="text-xs text-slate-500">{values.medical_notes.length} / {MAX_NOTES}</p>
          <FieldError msg={errors.medical_notes} />
        </label>

        {serverError && <p className="text-sm text-red-600">{serverError}</p>}

        <div className="flex gap-2">
          <button
            type="submit"
            disabled={busy || !canCreate}
            className="bg-teal-600 text-white text-sm px-4 py-2 rounded hover:bg-teal-700 disabled:opacity-50"
          >
            {busy ? 'Saving...' : 'Save resident'}
          </button>
          {onCancel && (
            <button
              type="button"
              onClick={onCancel}
              disabled={busy}
              className="border text-slate-700 text-sm px-4 py-2 rounded hover:bg-slate-50 disabled:opacity-50"
            >
              Cancel
            </button>
          )}
        </div>
      </form>

      {result && (
        <div className="border rounded p-3 text-sm space-y-2">
          <p className="font-medium">Saved: {result.full_name}</p>

          {!result.extraction && (
            <p className="text-slate-600">No medical notes, so no extraction ran.</p>
          )}

          {result.extraction?.status === 'completed' && (
            <p className="text-teal-700">
              Extraction completed: {result.extraction.candidates_found} new fact(s),
              {' '}{result.extraction.skipped_duplicates} already seen. They are in Fact review as
              unverified. Nothing is approved yet.
            </p>
          )}

          {result.extraction?.status === 'failed' && (
            <div className="bg-red-50 border border-red-200 rounded p-2 text-red-800 space-y-2">
              <p className="font-medium">Extraction failed. The resident and notes are saved.</p>
              <p className="text-xs">{result.extraction.error}</p>
              {canExtract && (
                <button
                  onClick={retry}
                  disabled={busy}
                  className="bg-slate-700 text-white text-xs px-3 py-1.5 rounded hover:bg-slate-800 disabled:opacity-50"
                >
                  {busy ? 'Retrying...' : 'Retry extraction'}
                </button>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  )
}