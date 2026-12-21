import { useRef, useState } from 'react'
import { API } from '../api.js'

const ALLOWED_EXTENSIONS = ['.pdf', '.docx', '.txt']

export default function UploadDocument({ residentId, onUploaded }) {
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [uploading, setUploading] = useState(false)
  const inputRef = useRef(null)

  function handleFileChange(e) {
    const selected = e.target.files[0] || null
    setError('')
    setSuccess('')

    if (selected) {
      const ext = '.' + selected.name.split('.').pop().toLowerCase()
      if (!ALLOWED_EXTENSIONS.includes(ext)) {
        setError('Only .pdf, .docx and .txt files are allowed')
        setFile(null)
        inputRef.current.value = ''
        return
      }
    }
    setFile(selected)
  }

  async function handleUpload() {
    if (!file) return

    setUploading(true)
    setError('')
    setSuccess('')

    const formData = new FormData()
    formData.append('file', file)

    try {
      // No Content-Type here: the browser sets the multipart boundary itself
      const res = await fetch(`${API}/residents/${residentId}/documents`, {
        method: 'POST',
        headers: {
          'ngrok-skip-browser-warning': 'true',
          Authorization: `Bearer ${localStorage.getItem('token')}`,
        },
        body: formData,
      })

      if (res.status === 401) {
        localStorage.removeItem('token')
        localStorage.removeItem('user')
        window.location.reload()
        return
      }

      const data = await res.json().catch(() => null)

      if (!res.ok) {
        let message = 'Upload failed'
        if (typeof data?.detail === 'string') message = data.detail
        else if (Array.isArray(data?.detail) && data.detail[0]) message = data.detail[0].msg
        throw new Error(message)
      }

      setSuccess(`Uploaded ${data.filename}`)
      setFile(null)
      inputRef.current.value = ''
      onUploaded?.()
    } catch (err) {
      setError(err.message === 'Failed to fetch'
        ? "Can't reach the server. Please try again."
        : err.message)
    } finally {
      setUploading(false)
    }
  }

  return (
    <div className="bg-white rounded-xl shadow p-6 space-y-4 max-w-xl">
      <h3 className="text-lg font-semibold">Upload document</h3>
      <p className="text-sm text-slate-500">Accepted: PDF, Word (.docx), text (.txt)</p>

      <input
        ref={inputRef}
        type="file"
        accept=".pdf,.docx,.txt"
        onChange={handleFileChange}
        className="block w-full text-sm text-slate-600 file:mr-4 file:py-2 file:px-4 file:rounded file:border-0 file:bg-slate-100 hover:file:bg-slate-200"
      />

      {file && (
        <p className="text-sm text-slate-700">
          Selected: <span className="font-medium">{file.name}</span>
        </p>
      )}

      {error && <p className="text-red-600 text-sm">{error}</p>}
      {success && <p className="text-teal-700 text-sm">{success}</p>}

      <button
        onClick={handleUpload}
        disabled={!file || uploading}
        className="bg-slate-700 text-white px-4 py-2 rounded hover:bg-slate-800 disabled:opacity-50"
      >
        {uploading ? 'Uploading...' : 'Upload'}
      </button>
    </div>
  )
}