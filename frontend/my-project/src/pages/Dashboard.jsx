import ResidentList from '../components/ResidentList.jsx'

export default function Dashboard({ user, residents = [], loading, error, onOpenResident }) {
  return (
    <main className="flex-1 p-8 space-y-6">
      <div>
        <h2 className="text-2xl font-bold">Dashboard</h2>
        <p className="text-sm text-slate-500">Welcome, {user?.name ?? 'User'}</p>
      </div>

      <div className="bg-white rounded-xl shadow p-5 max-w-xs">
        <p className="text-sm text-slate-500">Residents monitored</p>
        <p className="text-3xl font-bold mt-1">{residents.length}</p>
      </div>

      <section className="space-y-3">
        <h3 className="text-lg font-semibold">Residents</h3>
        <p className="text-sm text-slate-500">Click a resident to open their Resident 360° page.</p>
        <ResidentList
          residents={residents}
          loading={loading}
          error={error}
          onSelect={onOpenResident}
        />
      </section>
    </main>
  )
}