export default function ResidentList({ residents, loading, error, onSelect }) {
  if (loading) return <p className="text-slate-500">Loading residents...</p>
  if (error) return <p className="text-red-600">{error}</p>
  if (residents.length === 0) return <p className="text-slate-500">No residents yet.</p>

  return (
    <div className="bg-white rounded-xl shadow overflow-hidden">
      <table className="w-full text-left text-sm">
        <thead className="bg-slate-50 text-slate-600">
          <tr>
            <th className="px-4 py-3">Name</th>
            <th className="px-4 py-3">Date of birth</th>
            <th className="px-4 py-3">Room</th>
            <th className="px-4 py-3">Medical notes</th>
          </tr>
        </thead>
        <tbody>
          {residents.map((r) => (
            <tr
              key={r.id}
              onClick={onSelect ? () => onSelect(r.id) : undefined}
              className={`border-t ${onSelect ? 'cursor-pointer hover:bg-slate-50' : ''}`}
            >
              <td className="px-4 py-3 font-medium">{r.full_name}</td>
              <td className="px-4 py-3">{r.date_of_birth}</td>
              <td className="px-4 py-3">{r.room || '-'}</td>
              <td className="px-4 py-3">{r.medical_notes || '-'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}