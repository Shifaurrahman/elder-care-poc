
import { useState, useEffect, useCallback } from 'react'
import { api } from './api.js'

import LoginPage from './pages/LoginPage.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Resident360 from './pages/Resident360.jsx'
import OntologyPage from './pages/OntologyPage.jsx'
import KnowledgeGraphPage from './pages/KnowledgeGraphPage.jsx'
import CarePlanSkillsPage from './pages/CarePlanSkillsPage.jsx'

import Sidebar from './components/Sidebar.jsx'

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

  // Load user permissions
  useEffect(() => {
    if (!user || !localStorage.getItem('token')) return

    api('/auth/permissions')
      .then((data) => setPermissions(data))
      .catch(() => handleLogout())
  }, [user])

  // Load residents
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

  // Load active ontology version
  useEffect(() => {
    if (!user) return

    api('/ontology/active')
      .then((data) => setOntology(data))
      .catch(() => setOntology(null))
  }, [user])

  // Login
  function handleLogin(data) {
    localStorage.setItem('token', data.access_token)
    localStorage.setItem(
      'user',
      JSON.stringify({
        name: data.name,
        role: data.role
      })
    )

    setPage('dashboard')
    setUser({ name: data.name, role: data.role })
  }

  // Logout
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

  // Open resident profile
  function handleOpenResident(id) {
    setSelectedId(id)
    setPage('resident')
  }

  // Resident created
  function handleResidentCreated(resident) {
    setSelectedId(resident.id)
    loadResidents()
  }

  if (!user) {
    return <LoginPage onLogin={handleLogin} />
  }

  return (
    <div className="flex min-h-screen bg-slate-100">

      {/* Sidebar */}
      <Sidebar
        user={user}
        activePage={page}
        onNavigate={setPage}
        onLogout={handleLogout}
        ontologyVersion={ontology?.version}
        permissions={permissions}
      />

      {/* Dashboard */}
      {page === 'dashboard' && (
        <Dashboard
          user={user}
          residents={residents}
          loading={residentsLoading}
          error={residentsError}
          onOpenResident={handleOpenResident}
        />
      )}

      {/* Resident 360 */}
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

      {/* Ontology */}
      {page === 'ontology' && (
        <OntologyPage permissions={permissions} />
      )}

      {/* Knowledge Graph */}
      {page === 'graph' && (
        <KnowledgeGraphPage
          residents={residents}
          permissions={permissions}
        />
      )}

      {/* Care Plan Skills */}
      {page === 'careplan-skills' && permissions?.view_care_plan && (
        <CarePlanSkillsPage
          permissions={permissions}
        />
      )}

    </div>
  )
}
