import { Link } from 'react-router'
import { profilePath } from '../utils/links'
import React, { useContext, useEffect, useRef, useState } from 'react'
import ApiUrlContext from '../Api'
import { toast } from 'react-toastify'
import { authFetch } from '../utils/authFetch'
import { AlertTriangle, User, Camera, Handshake, Clock, ChevronDown, MessageSquare, Ban, Flag } from 'lucide-react'
import AdminMessageModal from './AdminMessageModal'
import AdminContentReport from './AdminContentReport'
import AdminRestrictionModal from './AdminRestrictionModal'
import { apiRequest, errorText } from '../utils/apiRequest'
import { CaseTimeline } from '../components/CaseTimeline'
import ReportSnapshot from './ReportSnapshot'
import ReportActions from './ReportActions'

const DECIDED = ['resolved', 'dismissed']

const STATUS_LABELS = {
  pending: 'Offen',
  investigating: 'In Bearbeitung',
  resolved: 'Erledigt',
  dismissed: 'Abgelehnt',
}

const STATUS_COLORS = {
  pending: 'bg-fp-amber/20 text-fp-amber border-fp-amber/30',
  investigating: 'bg-fp-cyan/20 text-fp-cyan border-fp-cyan/30',
  resolved: 'bg-green-500/20 text-green-400 border-green-500/30',
  dismissed: 'bg-fp-silver/10 text-fp-silver/60 border-fp-silver/20',
}

const CATEGORY_LABELS = {
  inappropriate_behavior: 'Unangemessenes Verhalten',
  fraud: 'Betrug / Täuschung',
  suspicious: 'Verdächtiges Verhalten',
  harassment: 'Belästigung',
  fake_listing: 'Gefälschte Anzeige',
  damaged_equipment: 'Beschädigtes Equipment',
  no_show: 'Nicht erschienen',
  other: 'Sonstiges',
  zuverlaessigkeit_widerspruch: 'Widerspruch Zuverlässigkeit',
  vorschaden_bestritten: 'Vorschaden bestritten',
  // Inhalts-Meldungen (server/core/moderation.py)
  threat: '🚨 Bedrohung / Gefahr',
  minors: '🚨 Gefährdung Minderjähriger',
  spam: 'Spam / Phishing',
  hate: 'Hass / Hetze',
}

const TYPE_LABELS = { person: 'Person', equipment: 'Anzeige', rental: 'Ausleihe', project: 'Projekt', review: 'Bewertung', place_review: 'Ortsbericht' }

const CONTENT_KIND_LABELS = { direct: 'Private Nachricht', team_chat: 'Team-Chat', comment: 'Kommentar' }

const TYPE_ICONS = {
  person: User,
  equipment: Camera,
  rental: Handshake,
  content: Flag,
  project: Flag,
  review: Flag,
  place_review: Flag,
}

function AdminReportList({ onStatsChange, focusId, onOpen }) {
  const apiUrl = useContext(ApiUrlContext)
  const [reports, setReports] = useState([])
  const [filter, setFilter] = useState('all')
  const [expandedId, setExpandedId] = useState(focusId)
  const [reasonText, setReasonText] = useState({})
  const focusRef = useRef(null)
  useEffect(() => { if (focusId) setExpandedId(focusId) }, [focusId])
  useEffect(() => { if (focusRef.current) focusRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [reports, focusId])
  const [messageTarget, setMessageTarget] = useState(null)
  const [restrictionTarget, setRestrictionTarget] = useState(null)

  const fetchReports = () => {
    const url = filter === 'all'
      ? `${apiUrl}admin/reports`
      : `${apiUrl}admin/reports?status=${filter}`
    authFetch(url)
      .then(r => r.ok ? r.json() : [])
      .then(data => setReports(data))
      .catch(() => {})
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps -- bewusst nur bei Filter-Wechsel neu laden; die Lade-Funktion entsteht bei jedem Rendern neu (als Abhaengigkeit: Endlosschleife)
  useEffect(() => { fetchReports() }, [apiUrl, filter])

  const updateStatus = async (reportId, newStatus) => {
    // Bei Erledigt/Abgelehnt bekommt die meldende Person Bescheid (+ optionale Rückmeldung), 2026-10-20
    const { ok, data } = await apiRequest(apiUrl, `admin/report/${reportId}`, 'PATCH', { status: newStatus, reason: reasonText[reportId] || '' })
    if (!ok) return toast.error(errorText(data))
    toast.success(`Status geändert: ${STATUS_LABELS[newStatus]}`)
    setReasonText(t => ({ ...t, [reportId]: '' }))
    fetchReports()
    if (onStatsChange) onStatsChange()
  }

  const tabs = [
    { key: 'all', label: 'Alle' },
    { key: 'pending', label: 'Offen' },
    { key: 'investigating', label: 'In Bearbeitung' },
    { key: 'resolved', label: 'Erledigt' },
    { key: 'dismissed', label: 'Abgelehnt' },
  ]



  return (
    <div>
      <h2 className="mb-4 text-xl font-bold text-fp-silver md:text-2xl">Meldungen</h2>

      {/* Filter Tabs */}
      <div className="flex gap-2 mb-6 flex-wrap">
        {tabs.map(tab => (
          <button
            key={tab.key}
            onClick={() => setFilter(tab.key)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
              filter === tab.key
                ? 'bg-fp-cyan/20 text-fp-cyan border border-fp-cyan/30'
                : 'bg-fp-dark-50 text-fp-silver/70 border border-fp-cyan/10 hover:text-fp-silver'
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {/* Reports List */}
      {reports.length === 0 ? (
        <div className="text-fp-silver/60 text-center py-12">Keine Meldungen gefunden.</div>
      ) : (
        <div className="space-y-3">
          {reports.map(report => {
            const TypeIcon = TYPE_ICONS[report.report_type] || AlertTriangle
            const isExpanded = expandedId === report.id

            return (
              <div key={report.id} ref={report.id === focusId ? focusRef : null} className={`scroll-mt-32 md:scroll-mt-6 bg-fp-dark-50 border rounded-lg overflow-hidden ${report.id === focusId ? 'border-fp-cyan' : 'border-fp-cyan/20'}`}>
                {/* Header Row */}
                <div
                  role="button" tabIndex={0} aria-expanded={isExpanded} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.currentTarget.click() } }}
                  className="flex items-center gap-4 p-4 cursor-pointer hover:bg-fp-dark-100 transition-colors"
                  onClick={() => { setExpandedId(isExpanded ? null : report.id); if (!isExpanded && onOpen) onOpen(report.id) }}
                >
                  <TypeIcon className="w-5 h-5 text-fp-silver/60 flex-shrink-0" />
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="text-fp-silver font-medium text-sm">
                        {CATEGORY_LABELS[report.category] || report.category}
                      </span>
                      <span className={`text-xs px-2 py-0.5 rounded-full border ${STATUS_COLORS[report.status]}`}>
                        {STATUS_LABELS[report.status]}
                      </span>
                      {report.is_emergency && (report.status === 'pending' || report.status === 'investigating') && (
                        <span className="text-xs px-2 py-0.5 rounded-full border border-red-500/50 bg-red-500/15 text-red-300">Notfall</span>
                      )}
                    </div>
                    <p className="text-fp-silver/60 text-xs mt-1 flex items-center gap-1">
                      <Clock className="w-3 h-3" />
                      {new Date(report.created_at).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })}
                      <span className="mx-1">·</span>
                      Typ: {report.report_type === 'content' ? CONTENT_KIND_LABELS[report.content_kind] || 'Inhalt' : TYPE_LABELS[report.report_type] || report.report_type}
                    </p>
                  </div>
                  <ChevronDown className={`w-4 h-4 text-fp-silver/60 transition-transform ${isExpanded ? 'rotate-180' : ''}`} />
                </div>

                {/* Expanded Details */}
                {isExpanded && (
                  <div className="border-t border-fp-cyan/10 p-4 space-y-4">
                    {/* Description */}
                    {report.description && (
                      <div>
                        <h4 className="text-fp-silver/70 text-xs font-semibold mb-1">Beschreibung</h4>
                        <p className="text-fp-silver text-sm">{report.description}</p>
                      </div>
                    )}

                    {/* Gemeldeter Inhalt: Ausschnitt + Entscheidung (eigener Baustein) */}
                    {report.report_type === 'content' && (
                      <AdminContentReport report={report} onChanged={() => { fetchReports(); if (onStatsChange) onStatsChange() }} />
                    )}

                    {/* Snapshot = Stand zum Meldezeitpunkt (ReportSnapshot.jsx) */}
                    {report.report_type !== 'content' && <ReportSnapshot report={report} />}
                    {report.report_type !== 'content' && <ReportActions report={report} onDone={() => { fetchReports(); if (onStatsChange) onStatsChange() }} />}

                    {/* Verlauf statt einem überschreibbaren Notizfeld (2026-10-20); alte Notiz bleibt lesbar */}
                    {report.admin_notes && <p className="text-xs text-fp-silver/60">Alte Notiz: {report.admin_notes}</p>}
                    <CaseTimeline caseType="report" caseId={report.id} onChanged={onStatsChange} compact />

                    {/* Resolved Info */}
                    {report.resolved_at && (
                      <div className="text-xs text-fp-silver/55">
                        Bearbeitet am {new Date(report.resolved_at).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })}
                        {report.resolved_by && ` von Admin #${report.resolved_by}`}
                      </div>
                    )}

                    {/* IDs */}
                    <div className="flex flex-wrap gap-4 text-xs text-fp-silver/55">
                      <span>Report #{report.id}</span>
                      {/* Klickbar (2026-10-06): Profile, Anzeige; die Ausleihe sieht ein Admin nur als Beteiligte:r */}
                      <span>Gemeldet von: <Link className="underline hover:text-fp-cyan" to={profilePath(report.reporter_type === 'admin' ? 'user' : report.reporter_type, report.reporter_id)}>{report.reporter_name || `#${report.reporter_id}`}</Link></span>
                      {(report.reported_user_id || report.reported_owner_id) && <span>Betrifft: <Link className="underline hover:text-fp-cyan" to={profilePath(report.reported_owner_id ? 'owner' : 'user', report.reported_owner_id || report.reported_user_id)}>{report.reported_name || `#${report.reported_owner_id || report.reported_user_id}`}</Link></span>}
                      {report.reported_equipment_id && <Link className="underline hover:text-fp-cyan" to={`/equipment/${report.reported_equipment_id}`}>Anzeige #{report.reported_equipment_id}</Link>}
                      {report.reported_agreement_id && <Link className="underline hover:text-fp-cyan" to={`/admin/agreements/${report.reported_agreement_id}`}>Ausleihe #{report.reported_agreement_id}</Link>}
                    </div>

                    {/* Quick Actions */}
                    <div className="flex flex-wrap gap-2 pt-2 border-t border-fp-cyan/10">
                      {/* Message reported user/owner */}
                      {report.reported_user_id && (
                        <button
                          onClick={() => setMessageTarget({ id: report.reported_user_id, type: 'user', name: report.reported_name || `#${report.reported_user_id}` })}
                          className="flex items-center gap-1.5 px-3 py-1.5 text-xs bg-fp-dark border border-fp-cyan/20 text-fp-silver/70 rounded-lg hover:text-fp-cyan hover:border-fp-cyan/30 transition-colors"
                        >
                          <MessageSquare className="w-3 h-3" /> Gemeldete Person anschreiben
                        </button>
                      )}
                      {report.reported_owner_id && (
                        <button
                          onClick={() => setMessageTarget({ id: report.reported_owner_id, type: 'owner', name: report.reported_name || `#${report.reported_owner_id}` })}
                          className="flex items-center gap-1.5 px-3 py-1.5 text-xs bg-fp-dark border border-fp-cyan/20 text-fp-silver/70 rounded-lg hover:text-fp-cyan hover:border-fp-cyan/30 transition-colors"
                        >
                          <MessageSquare className="w-3 h-3" /> Gemeldete Person anschreiben
                        </button>
                      )}
                      {/* Message reporter */}
                      <button
                        onClick={() => setMessageTarget({
                          id: report.reporter_id,
                          type: report.reporter_type,
                          name: report.reporter_name || `#${report.reporter_id}`
                        })}
                        className="flex items-center gap-1.5 px-3 py-1.5 text-xs bg-fp-dark border border-fp-cyan/20 text-fp-silver/70 rounded-lg hover:text-fp-cyan hover:border-fp-cyan/30 transition-colors"
                      >
                        <MessageSquare className="w-3 h-3" /> Meldende Person anschreiben
                      </button>
                      {/* Restrict reported user */}
                      {report.reported_user_id && (
                        <button
                          onClick={() => setRestrictionTarget({ id: report.reported_user_id, type: 'user', name: report.reported_name || `#${report.reported_user_id}` })}
                          className="flex items-center gap-1.5 px-3 py-1.5 text-xs bg-fp-dark border border-fp-amber/20 text-fp-silver/70 rounded-lg hover:text-fp-amber hover:border-fp-amber/30 transition-colors"
                        >
                          <Ban className="w-3 h-3" /> Nutzer sperren/einschränken
                        </button>
                      )}
                      {report.reported_owner_id && (
                        <button
                          onClick={() => setRestrictionTarget({ id: report.reported_owner_id, type: 'owner', name: report.reported_name || `#${report.reported_owner_id}` })}
                          className="flex items-center gap-1.5 px-3 py-1.5 text-xs bg-fp-dark border border-fp-amber/20 text-fp-silver/70 rounded-lg hover:text-fp-amber hover:border-fp-amber/30 transition-colors"
                        >
                          <Ban className="w-3 h-3" /> Anbieter sperren/einschränken
                        </button>
                      )}
                    </div>

                    {/* Status Actions */}
                    {report.report_type !== 'content' && (report.status === 'pending' || report.status === 'investigating') && (
                      <textarea aria-label="Rückmeldung an die meldende Person" value={reasonText[report.id] || ''} onChange={e => setReasonText(t => ({ ...t, [report.id]: e.target.value }))} rows={2} maxLength={1000}
                        placeholder="Rückmeldung an die meldende Person (optional, bei Erledigt/Abgelehnt)"
                        className="w-full px-3 py-2 bg-fp-dark border border-fp-cyan/20 rounded-lg text-fp-silver text-sm placeholder-fp-silver/55 focus:outline-none focus:border-fp-cyan" />
                    )}
                    <div className="flex flex-wrap gap-2 pt-2">
                      {['pending', 'investigating', 'resolved', 'dismissed'].map(status => (
                        <button
                          key={status}
                          onClick={() => updateStatus(report.id, status)}
                          // Entschieden -> erst wieder öffnen, dann anders entscheiden (sonst zwei Nachrichten an die meldende Person, F47)
                          disabled={report.status === status || (DECIDED.includes(report.status) && DECIDED.includes(status))}
                          className={`px-3 py-1.5 text-xs rounded-lg border transition-colors ${
                            report.status === status
                              ? `${STATUS_COLORS[status]} opacity-100`
                              : 'bg-fp-dark border-fp-cyan/10 text-fp-silver/60 hover:text-fp-silver hover:border-fp-cyan/30 disabled:opacity-40 disabled:hover:text-fp-silver/60'
                          }`}
                        >
                          {STATUS_LABELS[status]}
                        </button>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}

      <AdminMessageModal
        show={!!messageTarget}
        onClose={() => setMessageTarget(null)}
        recipientId={messageTarget?.id}
        recipientType={messageTarget?.type}
        recipientName={messageTarget?.name}
      />

      <AdminRestrictionModal
        show={!!restrictionTarget}
        onClose={() => setRestrictionTarget(null)}
        targetId={restrictionTarget?.id}
        targetType={restrictionTarget?.type}
        targetName={restrictionTarget?.name}
        currentState={null}
        onApplied={() => { if (onStatsChange) onStatsChange() }}
      />
    </div>
  )
}

export default AdminReportList
