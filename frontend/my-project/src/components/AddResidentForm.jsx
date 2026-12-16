import { useState } from 'react'
import { api } from '../api.js'

const emptyForm = {
  full_name: '',
  date_of_birth: '',
  room: '',
  medical_notes: '',
}

export default function AddResidentForm({ onCreated, onCancel }) {
  const [form, setForm] = useState(emptyForm)
  const [error, setError] = useState('')
  const [saving, setSaving] = useState(false)

  function handleChange(e) {
    setForm({ ...form, [e.target.name]: e.target.value })
  }

  async function handleSubmit(e) {
    e.preventDefault()
    setError('')
    setSaving(true)

    try {
      const created = await api('/residents', {
        method: 'POST',
        body: JSON.stringify({
          full_name: form.full_name,
          date_of_birth: form.date_of_birth,
          room: form.room || null,
          medical_notes: form.medical_notes || null,
        }),
      })
      setForm(emptyForm)
      onCreated(created)
    } catch (err) {
      setError(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="bg-white rounded-xl shadow p-6 space-y-4 max-w-xl"
    >
      <h3 className="text-lg font-semibold">New resident</h3>

      <div>
        <label className="block text-sm text-slate-600 mb-1">Full name</label>
        <input
          name="full_name"
          value={form.full_name}
          onChange={handleChange}
          className="w-full border rounded px-3 py-2"
        />
      </div>

      <div>
        <label className="block text-sm text-slate-600 mb-1">Date of birth</label>
        <input
          type="date"
          name="date_of_birth"
          value={form.date_of_birth}
          onChange={handleChange}
          className="w-full border rounded px-3 py-2"
        />
      </div>

      <div>
        <label className="block text-sm text-slate-600 mb-1">Room</label>
        <input
          name="room"
          value={form.room}
          onChange={handleChange}
          className="w-full border rounded px-3 py-2"
        />
      </div>

      <div>
        <label className="block text-sm text-slate-600 mb-1">
          Medical notes (conditions and allergies)
        </label>
        <textarea
          name="medical_notes"
          rows={3}
          value={form.medical_notes}
          onChange={handleChange}
          className="w-full border rounded px-3 py-2"
        />
      </div>

      {error && <p className="text-red-600 text-sm">{error}</p>}

      <div className="flex gap-3">
        <button
          type="submit"
          disabled={saving}
          className="bg-teal-600 text-white px-4 py-2 rounded hover:bg-teal-700 disabled:opacity-50"
        >
          {saving ? 'Saving...' : 'Save resident'}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="border px-4 py-2 rounded hover:bg-slate-100"
        >
          Cancel
        </button>
      </div>
    </form>
  )
}