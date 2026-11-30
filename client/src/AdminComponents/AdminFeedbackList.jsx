import React, { useContext, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import ApiUrlContext from '../Api'
import { toast } from 'react-toastify'
import { authFetch } from '../utils/authFetch'
import { MessageCircle, Bug, Lightbulb, ExternalLink, Check, Mail, Scale } from 'lucide-react'
import { getCookie } from '../utils/apiRequest'
import { profilePath, safeHref } from '../utils/links'
import { CaseTimeline } from '../components/CaseTimeline'
import AdminMessageModal from './AdminMessageModal'

const CATEGORY_ICONS = { bug: Bug, idea: Lightbulb, other: MessageCircle, contact: Mail, appeal: Scale }
const CATEGORY_LABELS = { bug: 'Bug', idea: 'Idee', other: 'Feedback', contact: 'Kontakt', appeal: 'Widerspruch' }
const CATEGORY_COLORS = {
  bug: 'bg-fp-magenta/20 text-fp-magenta-50 border-fp-magenta/30',
  idea: 'bg-fp-amber/20 text-fp-amber border-fp-amber/30',
  other: 'bg-fp-cyan/20 text-fp-cyan border-fp-cyan/30',
  contact: 'bg-fp-cyan/20 text-fp-cyan border-fp-cyan/30',
  appeal: 'bg-fp-amber/20 text-fp-amber border-fp-amber/30',
}

// Bezug eines Widerspruchs (Kontaktformular ?bezug=art:nr, 2026-10-20): Link zum Objekt + zum Protokoll-Verlauf
const REF_TEXT = { report: 'Meldung', project: 'Projekt', review: 'Bewertung (entfernt)', place_review: 'Ortsbericht (entfernt)',
  equipment: 'Anzeige', user: 'Konto', owner: 'Anbieter-Konto', org: 'Institution' }
const REF_AUDIT_TYPE = { org: 'organization' }
const KINDS = [['', 'Alle Arten'], ['appeal', 'Widersprüche'], ['contact', 'Kontakt'], ['feedback', 'Fehler & Ideen']]
const KIND_OF = { appeal: 'appeal', contact: 'contact', bug: 'feedback', idea: 'feedback', other: 'feedback' }
function Reference({ value }) {
  const [kind, id] = String(value).split(':')
  const to = { report: `/admin/reports/${id}`, org: `/admin/orgs/${id}`, project: `/project/${id}`, equipment: `/equipment/${id}`,
    user: profilePath('user', id), owner: profilePath('owner', id) }[kind]
  return (
    <span className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg bg-fp-amber/10 px-2 py-1 text-xs text-fp-silver/80">
      <span>Bezug: {REF_TEXT[kind] || kind} #{id}</span>
      {to && <Link to={to} className="text-fp-cyan hover:underline">Ansehen</Link>}
      <Link to={`/admin/audit?target_type=${REF_AUDIT_TYPE[kind] || kind}&target_id=${id}`} className="text-fp-cyan hover:underline">Maßnahmen im Protokoll</Link>
    </span>
  )
}

function AdminFeedbackList({ onStatsChange, focusId, onOpen }) {
  const apiUrl = useContext(ApiUrlContext)
  const [items, setItems] = useState([])
  const [filter, setFilter] = useState(focusId ? 'all' : 'open')
  const [openId, setOpenId] = useState(focusId)
  const [replyTo, setReplyTo] = useState(null)
  const [kind, setKind] = useState('')
  const focusRef = useRef(null)
  useEffect(() => { if (focusId) setOpenId(focusId) }, [focusId])
  useEffect(() => { if (focusRef.current) focusRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [items, focusId])

  const fetchItems = () => {
    authFetch(`${apiUrl}admin/feedback?status=${filter}`)
      .then(r => r.ok ? r.json() : [])
      .then(data => setItems(Array.isArray(data) ? data : []))
      .catch(() => {})
  }

  // eslint-disable-next-line react-hooks/exhaustive-deps -- bewusst nur bei Filter-Wechsel neu laden; die Lade-Funktion entsteht bei jedem Rendern neu (als Abhaengigkeit: Endlosschleife)
  useEffect(() => { fetchItems() }, [apiUrl, filter])

  const markResolved = (id) => {
    fetch(`${apiUrl}admin/feedback/${id}`, {
      method: 'PATCH',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      body: JSON.stringify({ status: 'resolved' }),
    }).then(r => {
      if (r.ok) {
        toast.success('Als erledigt markiert')
        fetchItems()
        if (onStatsChange) onStatsChange()
      }
    }).catch(() => toast.error('Netzwerkfehler'))
  }

  const shown = items.filter(i => !kind || KIND_OF[i.category] === kind)
  return (
    <div>
      <h2 className="mb-1 text-xl font-bold text-fp-silver md:text-2xl">Feedback, Kontakt & Widersprüche</h2>
      <p className="mb-4 text-sm text-fp-silver/60">Fehler-Meldungen und Ideen, Nachrichten aus dem Kontaktformular und Widersprüche gegen Entscheidungen der Moderation.</p>

      <div className="flex gap-2 mb-4">
        {['open', 'resolved', 'all'].map(f => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${
              filter === f
                ? 'bg-fp-cyan text-fp-dark'
                : 'bg-fp-dark-50 text-fp-silver border border-fp-cyan/20 hover:border-fp-cyan/50'
            }`}
          >
            {f === 'open' ? 'Offen' : f === 'resolved' ? 'Erledigt' : 'Alle'}
          </button>
        ))}
      </div>

      <div className="no-scrollbar mb-4 flex gap-2 overflow-x-auto">
        {KINDS.map(([k, l]) => {
          const n = k ? items.filter(i => KIND_OF[i.category] === k).length : items.length
          return <button key={k} type="button" onClick={() => setKind(k)} className={`shrink-0 rounded-full border px-3 py-1 text-xs ${kind === k ? 'border-fp-cyan bg-fp-cyan/15 text-fp-cyan' : 'border-fp-cyan/20 text-fp-silver/70'}`}>{l} ({n})</button>
        })}
      </div>

      <div className="space-y-3">
        {shown.map(item => {
          const Icon = CATEGORY_ICONS[item.category] || MessageCircle
          const senderPath = item.sender ? profilePath(item.sender.type, item.sender.id) : null
          const sender = item.sender ? (senderPath ? <Link to={senderPath} className="text-fp-cyan">{item.sender.name}</Link> : item.sender.name)
            : [item.contact_name, item.contact_email].filter(Boolean).join(' · ') || 'Anonym'
          return (
            <div key={item.id} ref={item.id === focusId ? focusRef : null} className={`scroll-mt-32 md:scroll-mt-6 bg-fp-dark-50 border rounded-lg p-4 ${item.id === focusId ? 'border-fp-cyan' : 'border-fp-cyan/20'}`}>
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-start gap-3 flex-1 min-w-0">
                  <span className={`px-2 py-1 rounded-full border text-xs font-medium flex items-center gap-1 flex-shrink-0 ${CATEGORY_COLORS[item.category] || CATEGORY_COLORS.other}`}>
                    <Icon className="w-3 h-3" />
                    {CATEGORY_LABELS[item.category] || 'Feedback'}
                  </span>
                  <div className="min-w-0 space-y-1">
                    {item.subject && <p className="text-sm font-semibold text-fp-silver break-words">{item.subject}</p>}
                    {item.reference && <Reference value={item.reference} />}
                    <p className="text-fp-silver text-sm whitespace-pre-wrap break-words">{item.message}</p>
                    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mt-2 text-xs text-fp-silver/60">
                      <span>{sender}</span>
                      {item.page_url && (
                        <a href={safeHref(item.page_url)} target="_blank" rel="noopener noreferrer" className="flex items-center gap-1 text-fp-cyan hover:text-fp-amber">
                          <ExternalLink className="w-3 h-3" /> Seite
                        </a>
                      )}
                      <span>{item.created_at ? new Date(item.created_at).toLocaleString('de-DE') : ''}</span>
                      <button type="button" onClick={() => { setOpenId(openId === item.id ? null : item.id); if (openId !== item.id && onOpen) onOpen(item.id) }} className="text-fp-cyan hover:underline">{openId === item.id ? 'Verlauf schließen' : 'Verlauf / Notiz'}</button>
                      {/* Antworten (2026-10-20): angemeldete Absender:innen per Nachricht, sonst per Mail-Adresse (falls angegeben) */}
                      {item.sender && <button type="button" onClick={() => setReplyTo(item.sender)} className="text-fp-cyan hover:underline">Antworten</button>}
                      {!item.sender && item.contact_email && <a href={`mailto:${item.contact_email}?subject=${encodeURIComponent(item.subject ? `Re: ${item.subject}` : 'Deine Nachricht an CrewKit')}`} className="text-fp-cyan hover:underline">Per Mail antworten</a>}
                    </div>
                  </div>
                </div>
                {item.status === 'open' && (
                  <button
                    onClick={() => markResolved(item.id)}
                    className="flex items-center gap-1 px-3 py-1.5 bg-green-500/20 text-green-400 border border-green-500/30 rounded-lg hover:bg-green-500/30 transition-colors text-xs font-medium flex-shrink-0"
                  >
                    <Check className="w-3.5 h-3.5" /> Erledigt
                  </button>
                )}
              </div>
              {item.admin_notes && <p className="mt-2 text-xs text-fp-silver/60">Alte Notiz: {item.admin_notes}</p>}
              {openId === item.id && <div className="mt-3"><CaseTimeline caseType="feedback" caseId={item.id} onChanged={onStatsChange} compact /></div>}
            </div>
          )
        })}
        {shown.length === 0 && (
          <div className="text-fp-silver/60 text-center py-8 text-sm">Kein Feedback in dieser Ansicht.</div>
        )}
      </div>
      <AdminMessageModal show={!!replyTo} onClose={() => setReplyTo(null)} recipientId={replyTo?.id} recipientType={replyTo?.type} recipientName={replyTo?.name} />
    </div>
  )
}

export default AdminFeedbackList
