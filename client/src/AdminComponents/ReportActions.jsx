import React, { useContext, useState } from 'react'
import { toast } from 'react-toastify'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'

// Gezielte Maßnahmen direkt aus einer Meldung (2026-10-20, server AdminModerate): statt nur "sperren" kann die Moderation
// genau das Gemeldete entfernen. Begründung Pflicht, geht an die betroffene Person (mit Widerspruchsweg); die Meldung wird erledigt.
function actionsFor(report) {
  const t = report.report_type
  if (t === 'person') {
    const person_type = report.reported_owner_id ? 'owner' : 'user'
    const id = report.reported_owner_id || report.reported_user_id
    return [
      { label: 'Profilbild entfernen', body: { kind: 'person', id, person_type, action: 'clear_image' } },
      { label: 'Profiltext entfernen', body: { kind: 'person', id, person_type, action: 'clear_bio' } },
    ]
  }
  if (t === 'equipment' && report.reported_equipment_id) return [{ label: 'Anzeige entfernen', equipment: report.reported_equipment_id }]
  if (t === 'project') return [{ label: 'Projekt verbergen', body: { kind: 'project', id: report.target_id, action: 'hide' } }]
  if (t === 'review') return [{ label: 'Bewertung entfernen', body: { kind: 'review', id: report.target_id, action: 'remove' } }]
  if (t === 'place_review') return [{ label: 'Ortsbericht entfernen', body: { kind: 'place_review', id: report.target_id, action: 'remove' } }]
  return []
}

export default function ReportActions({ report, onDone }) {
  const apiUrl = useContext(ApiUrlContext)
  const [reason, setReason] = useState('')
  const actions = actionsFor(report)
  if (!actions.length || !['pending', 'investigating'].includes(report.status)) return null
  const run = async (a) => {
    if (reason.trim().length < 10) return toast.error('Bitte begründen (mind. 10 Zeichen) – die Person bekommt den Text')
    if (!window.confirm(`${a.label}?`)) return
    const res = a.equipment
      ? await apiRequest(apiUrl, `admin/equipment/${a.equipment}`, 'DELETE', { reason })
      : await apiRequest(apiUrl, 'admin/moderate', 'POST', { ...a.body, reason, report_id: report.id })
    if (!res.ok) return toast.error(errorText(res.data))
    if (a.equipment) await apiRequest(apiUrl, `admin/report/${report.id}`, 'PATCH', { status: 'resolved', reason: 'Die Anzeige wurde entfernt.' })
    toast.success('Erledigt')
    setReason('')
    onDone && onDone()
  }
  return (
    <div className="space-y-2 rounded-lg border border-fp-magenta/30 p-3">
      <h4 className="text-xs font-semibold text-fp-silver/70">Maßnahme</h4>
      <textarea aria-label="Begründung" value={reason} onChange={(e) => setReason(e.target.value)} rows={2} maxLength={1000}
        placeholder="Begründung (Pflicht, geht an die betroffene Person)"
        className="w-full rounded-lg border border-fp-cyan/20 bg-fp-dark px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan" />
      <div className="flex flex-wrap gap-2">
        {actions.map(a => (
          <button key={a.label} type="button" onClick={() => run(a)} className="rounded-lg border border-fp-magenta/40 bg-fp-magenta/10 px-3 py-1.5 text-xs text-fp-magenta-50">{a.label}</button>
        ))}
      </div>
    </div>
  )
}
