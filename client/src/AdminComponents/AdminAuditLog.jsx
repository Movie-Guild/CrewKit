import React, { useContext, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import ApiUrlContext from '../Api'
import { authFetch } from '../utils/authFetch'
import { profilePath } from '../utils/links'
import { Clock, X } from 'lucide-react'

const ACTION_COLORS = {
  delete: 'text-fp-magenta-50',
  delete_user: 'text-fp-magenta-50',
  delete_owner: 'text-fp-magenta-50',
  delete_equipment: 'text-fp-magenta-50',
  update: 'text-fp-cyan',
  update_user: 'text-fp-cyan',
  update_owner: 'text-fp-cyan',
  update_report: 'text-fp-cyan',
  resolve_damage_claim: 'text-fp-cyan',
  create: 'text-fp-amber',
  send_message: 'text-fp-amber',
}

const ACTION_LABELS = {
  delete_user: 'Benutzer gelöscht',
  delete_owner: 'Anbieter gelöscht',
  delete_equipment: 'Equipment gelöscht',
  update_user: 'Benutzer bearbeitet',
  update_owner: 'Anbieter bearbeitet',
  update_report: 'Meldung bearbeitet',
  resolve_damage_claim: 'Schadensfall entschieden',
  send_message: 'Nachricht gesendet',
  // seit 2026-10-20
  archive_equipment: 'Anzeige archiviert', view_agreement: 'Ausleihe angesehen', view_person: 'Person angesehen',
  view_report_evidence: 'Meldungs-Ausschnitt angesehen', request_report_expansion: 'Mehr Zusammenhang angefragt', decide_report: 'Inhalts-Meldung entschieden',
  case_message: 'Nachricht im Fall', case_take: 'Fall übernommen', case_release: 'Fall abgegeben',
  org_application_approve: 'Institution freigeschaltet', org_application_reject: 'Bewerbung abgelehnt',
  org_license_approve: 'Lizenz freigeschaltet', org_license_reject: 'Lizenz abgelehnt', org_license_downgrade: 'Lizenz beendet',
  org_suspend: 'Institution gesperrt', org_reactivate: 'Institution freigegeben', org_transfer_owner: 'Gründer:in übertragen',
  community_request_approve: 'Community-Ort angenommen', community_request_reject: 'Community-Ort abgelehnt',
  moderate_project_hide: 'Projekt verborgen', moderate_project_unhide: 'Projekt wieder erlaubt', moderate_review_remove: 'Bewertung entfernt',
  moderate_place_review_remove: 'Ortsbericht entfernt', moderate_person_clear_image: 'Profilbild entfernt', moderate_person_clear_bio: 'Profiltext entfernt',
  verify_identity: 'Ausweis geprüft', revoke_verification: 'Ausweis-Prüfung widerrufen', reliability_waive: 'Zuverlässigkeit: nicht werten',
  reliability_unwaive: 'Zuverlässigkeit: wieder werten', delete_agreement: 'Ausleihe entfernt', feedback_resolved: 'Feedback erledigt',
  feedback_open: 'Feedback wieder geöffnet', review_equipment_value: 'Wert geprüft', csp_reset: 'CSP-Zähler geleert',
  moderate_equipment_unhide: 'Anzeige wieder erlaubt', delete_damage_entry: 'Schadens-Eintrag gelöscht', confirm_damage_entry: 'Schadens-Eintrag bestätigt',
  lock_apply: 'Konto gesperrt', lock_lift: 'Sperre aufgehoben', activity_apply: 'Aktivität eingeschränkt', activity_lift: 'Einschränkung aufgehoben',
  reset_2fa: 'Zwei-Faktor zurückgesetzt', announcement_create: 'Ankündigung veröffentlicht', announcement_end: 'Ankündigung beendet',
}
// Ziel auf Deutsch + Link (2026-10-20). Filter je Objekt per Adresse: /admin/audit?target_type=user&target_id=7
// (z. B. aus einem Widerspruch: „Maßnahmen im Protokoll“)
const TARGET_LABELS = {
  user: 'Benutzer', owner: 'Anbieter', equipment: 'Anzeige', report: 'Meldung', agreement: 'Ausleihe', organization: 'Institution',
  feedback: 'Feedback', damage_claim: 'Schadensfall', project: 'Projekt', review: 'Bewertung', place_review: 'Ortsbericht', system: 'System',
  org_application: 'Bewerbung', org_license: 'Lizenz', community_request: 'Community-Ort', org: 'Institution', announcement: 'Ankündigung',
}
const targetPath = (type, id) => ({
  user: profilePath('user', id), owner: profilePath('owner', id), report: `/admin/reports/${id}`, agreement: `/admin/agreements/${id}`,
  organization: `/admin/orgs/${id}`, org: `/admin/orgs/${id}`, damage_claim: `/admin/damage_claims/${id}`, feedback: `/admin/feedback/${id}`,
  equipment: `/equipment/${id}`, project: `/project/${id}`, org_license: `/admin/licenses/${id}`, org_application: `/admin/institutions/${id}`,
  community_request: `/admin/community/${id}`,
}[type])
const detailText = (d) => [d.name || d.title, d.reason && `Begründung: ${d.reason}`].filter(Boolean).join(' · ')
const FILTERS = [['', 'Alle'], ['view_', 'Abrufe'], ['moderate_', 'Maßnahmen'], ['org_', 'Institutionen'], ['case_', 'Fälle'], ['delete_', 'Löschen'], ['verify', 'Ausweis']]

const CLAIM_STATUS_LABELS = {
  resolved_deposit: 'über Kaution eingezogen',
  resolved_insurer: 'an Versicherung weitergegeben',
  dismissed: 'abgelehnt',
}

function AdminAuditLog({ isSuperAdmin }) {
  const apiUrl = useContext(ApiUrlContext)
  const [logs, setLogs] = useState([])
  const [action, setAction] = useState('')
  const [params, setParams] = useSearchParams()
  const targetType = params.get('target_type') || ''
  const targetId = params.get('target_id') || ''

  useEffect(() => {
    const q = new URLSearchParams()
    if (action) q.set('action', action)
    if (targetType) q.set('target_type', targetType)
    if (/^\d+$/.test(targetId)) q.set('target_id', targetId)
    authFetch(`${apiUrl}admin/audit-log?${q}`)
      .then(r => r.ok ? r.json() : [])
      .then(data => setLogs(Array.isArray(data) ? data : []))
      .catch(() => {})
  }, [apiUrl, action, targetType, targetId])

  const parseDetails = (detailsStr) => {
    try { return JSON.parse(detailsStr) } catch { return null }
  }

  return (
    <div>
      <h2 className="text-xl md:text-2xl font-bold text-fp-silver mb-3">Protokoll</h2>
      {targetType && (
        <button type="button" onClick={() => setParams({})} className="mb-3 inline-flex items-center gap-1.5 rounded-full border border-fp-amber/40 bg-fp-amber/10 px-3 py-1 text-xs text-fp-amber">
          Nur: {TARGET_LABELS[targetType] || targetType}{targetId ? ` #${targetId}` : ''} <X className="h-3 w-3" aria-label="Filter entfernen" />
        </button>
      )}
      <div className="no-scrollbar mb-4 flex gap-2 overflow-x-auto">
        {FILTERS.map(([k, l]) => (
          <button key={k} type="button" onClick={() => setAction(k)} className={`shrink-0 rounded-full border px-3 py-1 text-xs ${action === k ? 'border-fp-cyan bg-fp-cyan/15 text-fp-cyan' : 'border-fp-cyan/20 text-fp-silver/70'}`}>{l}</button>
        ))}
      </div>

      {logs.length === 0 ? (
        <div className="text-fp-silver/60 text-center py-12">Keine Einträge vorhanden.</div>
      ) : (
        <div tabIndex={0} role="region" aria-label="Tabelle Protokoll (seitlich scrollbar)" className="bg-fp-dark-50 border border-fp-cyan/20 rounded-lg overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-fp-cyan/20">
                <th className="text-left px-4 py-3 text-fp-silver/70 font-medium">Zeitpunkt</th>
                <th className="text-left px-4 py-3 text-fp-silver/70 font-medium">Aktion</th>
                {isSuperAdmin && <th className="text-left px-4 py-3 text-fp-silver/70 font-medium hidden md:table-cell">Von</th>}
                <th className="text-left px-4 py-3 text-fp-silver/70 font-medium hidden md:table-cell">Ziel</th>
                <th className="text-left px-4 py-3 text-fp-silver/70 font-medium hidden md:table-cell">Details</th>
              </tr>
            </thead>
            <tbody>
              {logs.map(log => {
                const details = parseDetails(log.details)
                const actionColor = ACTION_COLORS[log.action] || 'text-fp-silver'
                return (
                  <tr key={log.id} className="border-b border-fp-cyan/10 hover:bg-fp-dark-100 transition-colors">
                    <td className="px-4 py-3 text-fp-silver/60 whitespace-nowrap">
                      <div className="flex items-center gap-1.5">
                        <Clock className="w-3 h-3" />
                        {new Date(log.created_at).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: '2-digit', hour: '2-digit', minute: '2-digit' })}
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <span className={`font-medium ${actionColor}`}>
                        {ACTION_LABELS[log.action] || log.action}
                      </span>
                      {/* Handy: Ziel und Begründung unter der Aktion (die Spalten sind dort ausgeblendet) */}
                      <span className="mt-0.5 block text-xs text-fp-silver/60 md:hidden">
                        {log.target_type && `${TARGET_LABELS[log.target_type] || log.target_type}${log.target_id ? ` #${log.target_id}` : ''}`}
                        {details && detailText(details) && ` · ${detailText(details)}`}
                      </span>
                    </td>
                    {isSuperAdmin && (
                      <td className="px-4 py-3 text-fp-silver/60 hidden md:table-cell text-xs">
                        {log.admin_name}
                      </td>
                    )}
                    <td className="px-4 py-3 text-fp-silver/60 hidden md:table-cell">
                      {log.target_type && (log.target_id && targetPath(log.target_type, log.target_id)
                        ? <Link to={targetPath(log.target_type, log.target_id)} className="text-fp-cyan hover:underline">{TARGET_LABELS[log.target_type] || log.target_type} #{log.target_id}</Link>
                        : <span>{TARGET_LABELS[log.target_type] || log.target_type}{log.target_id ? ` #${log.target_id}` : ''}</span>)}
                    </td>
                    <td className="px-4 py-3 text-fp-silver/60 text-xs hidden md:table-cell max-w-xs">
                      {details && (
                        <span className="line-clamp-2" title={detailText(details)}>
                          {detailText(details)}
                          {details.old_status && details.new_status && `${details.old_status} → ${details.new_status}`}
                          {details.subject && `Betreff: ${details.subject}`}
                          {details.admin_notes_updated && 'Notiz aktualisiert'}
                          {details.on_vacation !== undefined && (details.on_vacation ? 'Eingeschränkt' : 'Freigegeben')}
                          {details.is_admin !== undefined && (details.is_admin ? 'Moderator-Rechte vergeben' : 'Moderator-Rechte entzogen')}
                          {log.action === 'resolve_damage_claim' && details.status && (
                            <>
                              {CLAIM_STATUS_LABELS[details.status] || details.status}
                              {details.deposit_amount_applied_cents > 0 && ` — ${(details.deposit_amount_applied_cents / 100).toFixed(2)} €`}
                            </>
                          )}
                        </span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

export default AdminAuditLog
