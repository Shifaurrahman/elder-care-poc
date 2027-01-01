import { useState } from 'react'
import { api } from '../api.js'

const NO_INFO_TEXT = 'No information recorded for this section.'

function fmt(v) {
  return v ? new Date(v).toLocaleString() : '-'
}

function isPlaceholder(item) {
  return item.sources.length === 0 && !item.needs_review && item.text === NO_INFO_TEXT
}

function groupBySection(items) {
  return items.reduce((acc, it) => {
    ;(acc[it.section] ||= []).push(it)
    return acc
  }, {})
}

function ItemRow({ item, plan, canReview, onChanged, onError }) {
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState(item.text)
  const [busy, setBusy] = useState(false)

  const placeholder = isPlaceholder(item)
  const rejected = item.status === 'rejected'
  const editable = canReview && item.status === 'active' && !placeholder
  const historical = item.sources.some((s) => s.is_historical)

  async function save() {
    if (!text.trim()) {
      onError('Item text cannot be empty')
      return
    }
    setBusy(true)
    onError('')
    try {
      await api(`/careplan/plans/${plan.id}/items/${item.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ text }),
      })
      setEditing(false)
      await onChanged()
    } catch (err) {
      onError(err.message)
    } finally {
      setBusy(false)
    }
  }

  async function reject() {
    if (!window.confirm('Remove this point from the draft? It stays in the record as rejected.')) return
    setBusy(true)
    onError('')
    try {
      await api(`/careplan/plans/${plan.id}/items/${item.id}/reject`, { method: 'POST' })
      await onChanged()
    } catch (err) {
      onError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const border = rejected ? 'border-slate-300'
    : item.needs_review ? 'border-orange-400'
    : item.is_suggestion ? 'border-violet-400'
    : placeholder ? 'border-slate-200'
    : 'border-teal-500'

  return (
    <li className={`border-l-4 pl-3 py-2 space-y-1 ${border} ${rejected ? 'opacity-50' : ''}`}>
      {editing ? (
        <div className="space-y-2">
          <textarea
            rows={3}
            value={text}
            onChange={(e) => setText(e.target.value)}
            className="w-full border rounded px-3 py-2 text-sm"
          />
          <div className="flex gap-2">
            <button
              onClick={save}
              disabled={busy}
              className="bg-teal-600 text-white text-xs px-3 py-1.5 rounded hover:bg-teal-700 disabled:opacity-50"
            >
              {busy ? 'Saving...' : 'Save'}
            </button>
            <button
              onClick={() => { setEditing(false); setText(item.text) }}
              className="border text-xs px-3 py-1.5 rounded hover:bg-slate-50"
            >
              Cancel
            </button>
          </div>
        </div>
      ) : (
        <p className={`text-sm ${placeholder ? 'italic text-slate-500' : ''} ${rejected ? 'line-through' : ''}`}>
          {item.text}
        </p>
      )}

      <div className="flex flex-wrap gap-2 text-xs">
        {item.is_suggestion && (
          <span className="px-2 py-0.5 rounded bg-violet-100 text-violet-800">Suggestion (not authorised)</span>
        )}
        {item.needs_review && !placeholder && (
          <span className="px-2 py-0.5 rounded bg-orange-100 text-orange-800">Needs review</span>
        )}
        {historical && (
          <span className="px-2 py-0.5 rounded bg-slate-200 text-slate-700">Historical, ended</span>
        )}
        {item.edited && (
          <span className="px-2 py-0.5 rounded bg-sky-100 text-sky-800">Edited</span>
        )}
        {rejected && (
          <span className="px-2 py-0.5 rounded bg-red-100 text-red-700">Rejected</span>
        )}
      </div>

      {item.edited && item.original_text && (
        <p className="text-xs text-slate-400">Original: {item.original_text}</p>
      )}

      {!placeholder && item.source_line && (
        <p className="text-xs text-slate-500">{item.source_line}</p>
      )}

      {item.sources.map((s) => (
        <blockquote key={s.fact_id} className="text-xs italic text-slate-600 border-l-2 border-slate-300 pl-2">
          "{s.excerpt}"
          <span className="not-italic text-slate-400"> · fact #{s.fact_id} · {s.fact_status}</span>
        </blockquote>
      ))}

      {item.review_note && <p className="text-xs text-orange-700">{item.review_note}</p>}

      {editable && !editing && (
        <div className="flex gap-2 pt-1">
          <button
            onClick={() => setEditing(true)}
            disabled={busy}
            className="border text-xs px-2 py-1 rounded hover:bg-slate-50"
          >
            Edit
          </button>
          <button
            onClick={reject}
            disabled={busy}
            className="border border-red-300 text-red-700 text-xs px-2 py-1 rounded hover:bg-red-50"
          >
            Reject
          </button>
        </div>
      )}
    </li>
  )
}

export default function CarePlanView({ plan, permissions = {}, onChanged, onError }) {
  const isDraft = plan.status === 'draft'
  const canReview = !!permissions.review_care_plan && isDraft
  const canApprove = !!permissions.approve_care_plan && isDraft
  const [busy, setBusy] = useState(false)

  const grouped = groupBySection(plan.items)
  const sectionTitles = [...new Set(plan.items.map((i) => i.section))]
  const title = plan.category.charAt(0).toUpperCase() + plan.category.slice(1)

  async function approve() {
    const ok = window.confirm(
      'Approve this care plan? It will be locked. The previous approved plan for this category is kept, marked as replaced.'
    )
    if (!ok) return
    setBusy(true)
    onError('')
    try {
      await api(`/careplan/plans/${plan.id}/approve`, { method: 'POST' })
      await onChanged()
    } catch (err) {
      onError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="bg-white rounded-xl shadow p-5 space-y-5">
      <div className="flex justify-between items-start gap-3">
        <div className="space-y-1">
          <h4 className="font-semibold">{title} plan · version {plan.version_no}</h4>
          <p className="text-xs text-slate-500">
            Skill version {plan.skill_version_label ?? '-'} · Generated {fmt(plan.generated_at)}
            {plan.model ? ` · ${plan.model}` : ''}
          </p>
          {plan.status === 'approved' && (
            <p className="text-xs text-teal-700">Approved {fmt(plan.approved_at)}</p>
          )}
          {!isDraft && plan.status !== 'approved' && (
            <p className="text-xs text-slate-500">This plan is replaced. It is kept for the record.</p>
          )}
        </div>
        {canApprove && (
          <button
            onClick={approve}
            disabled={busy}
            className="bg-violet-600 text-white text-sm px-3 py-1.5 rounded hover:bg-violet-700 disabled:opacity-50"
          >
            {busy ? 'Approving...' : 'Approve plan'}
          </button>
        )}
      </div>

      {plan.items.length === 0 && <p className="text-sm text-slate-500">No points in this plan.</p>}

      {sectionTitles.map((sectionTitle) => (
        <section key={sectionTitle} className="space-y-2">
          <h5 className="font-semibold text-sm border-b pb-1">{sectionTitle}</h5>
          <ul className="space-y-3">
            {grouped[sectionTitle].map((it) => (
              <ItemRow
                key={it.id}
                item={it}
                plan={plan}
                canReview={canReview}
                onChanged={onChanged}
                onError={onError}
              />
            ))}
          </ul>
        </section>
      ))}

      {plan.information_not_in_records?.length > 0 && (
        <div className="bg-slate-50 rounded p-3 text-sm space-y-1">
          <p className="font-medium">Information not in the records</p>
          <ul className="list-disc pl-5 text-slate-600">
            {plan.information_not_in_records.map((g, i) => <li key={i}>{g}</li>)}
          </ul>
        </div>
      )}

      {plan.conflicts?.length > 0 && (
        <div className="bg-amber-50 border border-amber-200 rounded p-3 text-sm space-y-1">
          <p className="font-medium text-amber-900">Conflicts for the care team to confirm</p>
          <ul className="list-disc pl-5 text-amber-800">
            {plan.conflicts.map((c, i) => <li key={i}>{c}</li>)}
          </ul>
        </div>
      )}

      {plan.warnings?.length > 0 && (
        <div className="text-xs text-slate-500 space-y-0.5">
          {plan.warnings.map((w, i) => <p key={i}>Note: {w}</p>)}
        </div>
      )}
    </div>
  )
}