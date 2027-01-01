
const navItems = [
  { label: 'Dashboard', key: 'dashboard', enabled: true },
  { label: 'Resident 360° & Care', key: 'resident', enabled: true, badge: 'P1' },
  { label: 'Ontology & Amendments', key: 'ontology', enabled: true, badge: 'P2' },
  { label: 'Knowledge Graph', key: 'graph', enabled: true, badge: 'Core' },
  { label: 'Care Plan Skills', key: 'careplan-skills', permission: 'view_care_plan', badge: 'P2' },
  { label: 'AI Skills & Governance', key: 'skills', enabled: false, badge: 'P2' },
  { label: 'Predictive Intelligence', key: 'predictive', enabled: false, badge: 'P3' },
  { label: 'Compliance & Audit', key: 'compliance', enabled: false, badge: 'CQC' },
]

export default function Sidebar({
  user,
  activePage,
  onNavigate,
  onLogout,
  ontologyVersion,
  permissions
}) {
  const visibleNavItems = navItems.filter((item) => {
    if (item.permission) {
      return Boolean(permissions?.[item.permission])
    }
    return true
  })

  return (
    <aside className="w-64 min-h-screen bg-slate-900 text-slate-200 flex flex-col">

      {/* Header */}
      <div className="px-6 py-6 border-b border-slate-800">
        <h1 className="text-xl font-bold text-white">CuraGraph AI</h1>
        <p className="text-xs text-teal-400 mt-1">MVP Phase 2</p>
        <p className="text-xs text-slate-400 mt-1">
          Ontology v{ontologyVersion ?? '-'}
        </p>
      </div>

      {/* Navigation */}
      <nav className="flex-1 px-3 py-4 space-y-1">
        {visibleNavItems.map((item) => {
          const isActive = item.key === activePage
          const isEnabled = item.enabled !== false

          return (
            <button
              key={item.key}
              disabled={!isEnabled}
              onClick={() => onNavigate(item.key)}
              className={`w-full flex justify-between items-center px-3 py-2 rounded-lg text-sm text-left
                ${isActive ? 'bg-teal-600 text-white' : ''}
                ${isEnabled && !isActive ? 'hover:bg-slate-800' : ''}
                ${!isEnabled ? 'opacity-40 cursor-not-allowed' : ''}`}
            >
              <span>{item.label}</span>

              {item.badge && (
                <span className="text-[10px] bg-slate-700 text-slate-300 px-2 py-0.5 rounded">
                  {item.badge}
                </span>
              )}
            </button>
          )
        })}
      </nav>

      {/* User Profile */}
      <div className="px-6 py-4 border-t border-slate-800">
        <p className="text-sm text-white">{user.name}</p>
        <p className="text-xs text-slate-400 mb-3">{user.role}</p>

        <button
          onClick={onLogout}
          className="w-full border border-slate-700 rounded px-3 py-2 text-sm hover:bg-slate-800"
        >
          Logout
        </button>
      </div>

    </aside>
  )
}
