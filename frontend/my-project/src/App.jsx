import { useState, useEffect, useCallback } from 'react'
import { api } from './api.js'
import LoginPage from './pages/LoginPage.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Resident360 from './pages/Resident360.jsx'
import OntologyPage from './pages/OntologyPage.jsx'
import Sidebar from './components/Sidebar.jsx'
import KnowledgeGraphPage from './pages/KnowledgeGraphPage.jsx'

export default function App() {
  const [user, setUser] = useState(() => {
    const saved = localStorage.getItem('user')
    return saved ? JSON.parse(saved) : null
  })
  const [permissions, setPermissions] = useState({})
  const [page, setPage] = useState('dashboard')
  const [residents, setResidents] = useState([])
  const [residentsLoading, setResidentsLoading] = useState(true)
  const [residentsError, setResidentsError] = useState('')
  const [selectedId, setSelectedId] = useState(null)
  const [ontology, setOntology] = useState(null)

  // After login (or page reload), load what this user is allowed to do
  useEffect(() => {
    if (!user || !localStorage.getItem('token')) return
    api('/auth/permissions')
      .then((data) => setPermissions(data))
      .catch(() => handleLogout())
  }, [user])

  const loadResidents = useCallback(async () => {
    setResidentsLoading(true)
    setResidentsError('')
    try {
      const data = await api('/residents')
      setResidents(data)
      setSelectedId((current) => current ?? (data[0]?.id ?? null))
    } catch (err) {
      setResidentsError(err.message)
    } finally {
      setResidentsLoading(false)
    }
  }, [])

  useEffect(() => {
    if (user) loadResidents()
  }, [user, loadResidents])

  // Load the active ontology version for the sidebar
  useEffect(() => {
    if (!user) return
    api('/ontology/active')
      .then((data) => setOntology(data))
      .catch(() => setOntology(null))
  }, [user])

  function handleLogin(data) {
    localStorage.setItem('token', data.access_token)
    localStorage.setItem('user', JSON.stringify({ name: data.name, role: data.role }))
    setPage('dashboard')
    setUser({ name: data.name, role: data.role })
  }

  function handleLogout() {
    localStorage.removeItem('token')
    localStorage.removeItem('user')
    setPermissions({})
    setResidents([])
    setSelectedId(null)
    setOntology(null)
    setPage('dashboard')
    setUser(null)
  }

  function handleOpenResident(id) {
    setSelectedId(id)
    setPage('resident')
  }

  function handleResidentCreated(resident) {
    setSelectedId(resident.id)
    loadResidents()
  }

  if (!user) {
    return <LoginPage onLogin={handleLogin} />
  }

  return (
    <div className="flex min-h-screen bg-slate-100">
      <Sidebar
        user={user}
        activePage={page}
        onNavigate={setPage}
        onLogout={handleLogout}
        ontologyVersion={ontology?.version}
      />

      {page === 'dashboard' && (
        <Dashboard
          user={user}
          residents={residents}
          loading={residentsLoading}
          error={residentsError}
          onOpenResident={handleOpenResident}
        />
      )}

      {page === 'resident' && (
        <Resident360
          residents={residents}
          loading={residentsLoading}
          error={residentsError}
          selectedId={selectedId}
          onSelect={setSelectedId}
          onResidentCreated={handleResidentCreated}
          permissions={permissions}
        />
      )}

      {page === 'ontology' && <OntologyPage permissions={permissions} />}

      {page === 'graph' && <KnowledgeGraphPage residents={residents} permissions={permissions} />}
    </div>
  )
}