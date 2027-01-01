
import { useState } from 'react'

import AddResidentForm from '../components/AddResidentForm.jsx'
import UploadDocument from '../components/UploadDocument.jsx'
import DocumentList from '../components/DocumentList.jsx'
import FactReview from '../components/FactReview.jsx'
import CarePlanTab from '../components/CarePlanTab.jsx'

const TABS = [
  { key: 'documents', label: 'Document Ingestion' },
  { key: 'careplan', label: 'Care plan', permission: 'view_care_plan' },
  { key: 'daily', label: 'Daily Care & Voice Capture', comingSoon: true },
]

export default function Resident360({
  residents,
  loading,
  error,
  selectedId,
  onSelect,
  onResidentCreated,
  permissions,
}) {
  const [tab, setTab] = useState('documents')
  const [showAdd, setShowAdd] = useState(false)
  const [refreshKey, setRefreshKey] = useState(0)
  const [factsKey, setFactsKey] = useState(0)

  const resident = residents.find((r) => r.id === selectedId)

  // Show only tabs the user has permission to access
  const visibleTabs = TABS.filter((t) => {
    if (t.permission) {
      return Boolean(permissions?.[t.permission])
    }
    return true
  })

  return (
    <main className="flex-1 p-8 space-y-6">

      {/* Page Header */}
      <div className="flex justify-between items-center">
        <div>
          <h2 className="text-2xl font-bold">
            Resident 360° & Care
          </h2>
          <p className="text-sm text-slate-500">
            Documents and daily care for one resident
          </p>
        </div>

        {permissions.create_resident && !showAdd && (
          <button
            onClick={() => setShowAdd(true)}
            className="bg-teal-600 text-white px-4 py-2 rounded hover:bg-teal-700"
          >
            + Add resident
          </button>
        )}
      </div>

      {/* Add Resident */}
      {showAdd && permissions.create_resident && (
        <AddResidentForm
          canCreate={permissions.create_resident}
          canExtract={permissions.extract_facts}
          onCreated={(created) => {
            setShowAdd(false)
            onResidentCreated(created)
          }}
          onExtracted={() => setFactsKey((k) => k + 1)}
          onCancel={() => setShowAdd(false)}
        />
      )}

      {/* Loading and Error */}
      {loading && (
        <p className="text-slate-500">Loading residents...</p>
      )}

      {error && (
        <p className="text-red-600">{error}</p>
      )}

      {!loading && !error && residents.length === 0 && !showAdd && (
        <p className="text-slate-500">
          No residents yet.
          {permissions.create_resident &&
            ' Click + Add resident to create one.'}
        </p>
      )}

      {/* Resident Details and Tabs */}
      {residents.length > 0 && (
        <>
          {/* Resident Selection */}
          <div className="flex items-center gap-3">
            <label className="text-sm text-slate-600">
              Resident
            </label>

            <select
              value={selectedId ?? ''}
              onChange={(e) => onSelect(Number(e.target.value))}
              className="border rounded px-3 py-2 bg-white"
            >
              {residents.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.full_name} ({r.room || 'no room'})
                </option>
              ))}
            </select>
          </div>

          {/* Resident Profile */}
          {resident && (
            <div className="bg-white rounded-xl shadow p-5">
              <h3 className="text-xl font-semibold">
                {resident.full_name}
              </h3>

              <p className="text-sm text-slate-500 mt-1">
                Date of birth: {resident.date_of_birth} · Room: {resident.room || '-'}
              </p>

              {resident.medical_notes && (
                <p className="text-sm text-slate-700 mt-3">
                  <span className="font-medium">
                    Medical notes:
                  </span>{' '}
                  {resident.medical_notes}
                </p>
              )}
            </div>
          )}

          {/* Tabs */}
          <div className="flex gap-2 border-b">
            {visibleTabs.map((t) => (
              <button
                key={t.key}
                disabled={t.comingSoon}
                onClick={() => setTab(t.key)}
                className={`px-4 py-2 text-sm -mb-px border-b-2
                  ${
                    tab === t.key
                      ? 'border-teal-600 text-teal-700 font-medium'
                      : 'border-transparent text-slate-500'
                  }
                  ${t.comingSoon ? 'opacity-40 cursor-not-allowed' : ''}`}
              >
                {t.label}

                {t.comingSoon && (
                  <span className="ml-2 text-xs">(later)</span>
                )}
              </button>
            ))}
          </div>

          {/* Document Ingestion Tab */}
          {tab === 'documents' && resident && (
            <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 items-start">

              {/* Left: Upload and Document List */}
              <div className="space-y-6">

                {permissions.upload_file && (
                  <UploadDocument
                    key={resident.id}
                    residentId={resident.id}
                    onUploaded={() => {
                      setRefreshKey((k) => k + 1)
                      setFactsKey((k) => k + 1)
                    }}
                  />
                )}

                <section className="space-y-3">
                  <h4 className="font-semibold">
                    Uploaded files
                  </h4>

                  <DocumentList
                    residentId={resident.id}
                    refreshKey={refreshKey}
                    canExtract={permissions.extract_facts}
                    onExtracted={() => setFactsKey((k) => k + 1)}
                  />
                </section>

              </div>

              {/* Right: Fact Review */}
              <div>
                <FactReview
                  key={resident.id}
                  residentId={resident.id}
                  canReview={permissions.review_facts}
                  refreshKey={factsKey}
                />
              </div>

            </div>
          )}

          {/* Care Plan Tab */}
          {tab === 'careplan' && resident && permissions.view_care_plan && (
            <CarePlanTab
              residentId={resident.id}
              permissions={permissions}
            />
          )}

        </>
      )}

    </main>
  )
}
