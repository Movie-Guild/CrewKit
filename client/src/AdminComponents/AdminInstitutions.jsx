import React, { useCallback, useContext, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import { Building2, Check, X, ExternalLink } from 'lucide-react'
import ApiUrlContext from '../Api'
import { authFetch } from '../utils/authFetch'
import { profilePath, safeHref } from '../utils/links'
import { getCookie } from '../utils/apiRequest'
import { CaseTimeline } from '../components/CaseTimeline'

// Bewerbungen als Institution prüfen (2026-10-19, server routes/orgs.py AdminOrgApplications).
// Annehmen richtet Bereich + Anbieter-Konto ein, die Person wird Gründer:in. Ablehnen braucht eine Begründung
// (geht als Glocke an die Person). Prüf-Hilfen: Website, Domain der Kontakt-E-Mail, Adresse.
const FILTERS = [['pending', 'Offen'], ['active', 'Freigeschaltet'], ['rejected', 'Abgelehnt'], ['all', 'Alle']]

function Fact({ label, children }) {
  if (!children && children !== 0) return null
  return <div><dt className="text-xs text-fp-silver/60">{label}</dt><dd className="text-sm text-fp-silver break-words">{children}</dd></div>
}

function AdminInstitutions({ onStatsChange, focusId, onOpen }) {
  const apiUrl = useContext(ApiUrlContext)
  // Direktlink auf einen Fall (Glocke): alle laden, damit auch schon entschiedene Bewerbungen erscheinen
  const [filter, setFilter] = useState(focusId ? 'all' : 'pending')
  const [items, setItems] = useState([])
  const [notes, setNotes] = useState({})
  const focusRef = useRef(null)
  useEffect(() => { if (focusRef.current) focusRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [items, focusId])

  const load = useCallback(() => {
    authFetch(`${apiUrl}admin/org-applications?status=${filter}`)
      .then(r => (r.ok ? r.json() : []))
      .then(d => setItems(Array.isArray(d) ? d : []))
      .catch(() => setItems([]))
  }, [apiUrl, filter])
  useEffect(() => { load() }, [load])

  // Doppelklick schickt sonst zwei Entscheidungen (zwei Glocken an die Beteiligten), F47
  const sending = useRef(false)
  const decide = async (item, action) => {
    if (sending.current) return
    sending.current = true
    try { await decideNow(item, action) } finally { sending.current = false }
  }
  const decideNow = async (item, action) => {
    const note = (notes[item.id] || '').trim()
    if (action === 'reject' && note.length < 10) { toast.error('Bitte kurz begründen (mind. 10 Zeichen)'); return }
    if (action === 'approve' && !window.confirm(`${item.name} freischalten? Es entsteht ein Bereich mit Anbieter-Konto.`)) return
    const r = await authFetch(`${apiUrl}admin/org-applications/${item.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      body: JSON.stringify({ action, note }),
    })
    const data = await r.json().catch(() => ({}))
    if (!r.ok) { toast.error(data.error || 'Hat nicht geklappt'); return }
    toast.success(action === 'approve' ? 'Freigeschaltet' : 'Abgelehnt')
    load()
    onStatsChange && onStatsChange()
  }

  return (
    <div>
      <h1 className="flex items-center gap-2 text-xl font-bold text-fp-silver md:text-2xl"><Building2 className="w-6 h-6 text-fp-cyan" /> Bewerbungen als Institution</h1>
      <p className="mt-1 text-sm text-fp-silver/60">Prüfen: Website echt? Kontakt-E-Mail mit Domain der Institution? Adresse plausibel? Unklar → Rückfrage im Verlauf.</p>
      <div className="no-scrollbar mt-4 flex gap-2 overflow-x-auto">
        {FILTERS.map(([k, l]) => (
          <button key={k} type="button" onClick={() => setFilter(k)}
            className={`rounded-lg border px-3 py-1.5 text-sm ${filter === k ? 'border-fp-cyan/50 bg-fp-cyan/20 text-fp-cyan' : 'border-fp-cyan/20 text-fp-silver/70'}`}>{l}</button>
        ))}
      </div>
      <div className="mt-4 space-y-4">
        {items.length === 0 && <p className="text-sm text-fp-silver/60">Keine Einträge.</p>}
        {(focusId ? [...items].sort((a, b) => (b.id === focusId) - (a.id === focusId)) : items).map(item => {
          const a = item.application || {}
          const mailDomain = (a.contact_email || '').split('@')[1]
          const site = (a.website || '').replace(/^https?:\/\//, '').split('/')[0]
          const domainMatch = mailDomain && (site.endsWith(mailDomain) || mailDomain.endsWith(site.replace(/^www\./, '')) || mailDomain === a.email_domain)
          const applicant = profilePath(item.applicant?.type, item.applicant?.id)
          return (
            <div key={item.id} ref={item.id === focusId ? focusRef : null} className={`scroll-mt-32 md:scroll-mt-6 rounded-lg border bg-fp-dark-50 p-4 md:p-5 ${item.id === focusId ? 'border-fp-cyan' : 'border-fp-cyan/20'}`}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <button type="button" onClick={() => onOpen && onOpen(item.id)} className="text-left text-lg font-semibold text-fp-silver hover:text-fp-cyan">{item.name}</button>
                  {item.status !== 'pending' && <span className={`ml-2 text-xs ${item.status === 'active' ? 'text-green-400' : 'text-fp-magenta-50'}`}>{item.status === 'active' ? 'freigeschaltet' : 'abgelehnt'}</span>}
                  <p className="text-xs text-fp-silver/60">{item.kind_text} · eingegangen {new Date(item.created_at).toLocaleString('de-DE')}</p>
                </div>
                {item.status === 'active' && item.slug && <Link to={`/org/${item.slug}`} className="text-sm text-fp-cyan">Zum Bereich ›</Link>}
              </div>
              <dl className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <Fact label="Ansprechperson">{applicant ? <Link to={applicant} className="text-fp-cyan">{item.applicant?.name}</Link> : item.applicant?.name}{a.contact_role ? ` · ${a.contact_role}` : ''}</Fact>
                <Fact label="Dienstliche E-Mail">{a.contact_email}{mailDomain && <span className={`ml-2 text-xs ${domainMatch ? 'text-green-400' : 'text-fp-amber'}`}>{domainMatch ? '✓ passt zur Website/Domain' : '⚠ andere Domain als Website'}</span>}</Fact>
                <Fact label="Website">{a.website && <a href={safeHref(a.website)} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-center gap-1 text-fp-cyan">{site} <ExternalLink className="w-3 h-3" /></a>}</Fact>
                <Fact label="Adresse">{[a.street, `${a.postal_code || ''} ${a.city || ''}`.trim(), a.state].filter(Boolean).join(', ')}</Fact>
                <Fact label="E-Mail-Domain (Beitritt)">{a.email_domain}</Fact>
                <Fact label="Umfang">{`ca. ${a.expected_members ?? '?'} Mitglieder · ca. ${a.expected_items ?? '?'} Geräte · ${item.lending_text || ''}`}</Fact>
              </dl>
              {a.description && <p className="mt-3 whitespace-pre-line rounded-lg bg-fp-dark-100 p-3 text-sm text-fp-silver/80">{a.description}</p>}
              {item.review_note && item.status !== 'pending' && <p className="mt-3 text-xs text-fp-silver/60">Notiz: {item.review_note}</p>}
              <div className="mt-3"><CaseTimeline caseType="org_application" caseId={item.id} onChanged={onStatsChange} compact /></div>
              {item.status === 'pending' && (
                <div className="mt-4 space-y-2">
                  <textarea aria-label="Begründung" value={notes[item.id] || ''} onChange={(e) => setNotes(n => ({ ...n, [item.id]: e.target.value }))} rows={2} maxLength={1000}
                    placeholder="Begründung der Entscheidung (bei Ablehnung Pflicht, geht an die Person). Fragen vorher → Verlauf oben."
                    className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan" />
                  <div className="flex flex-wrap gap-2">
                    <button type="button" onClick={() => decide(item, 'approve')} className="inline-flex items-center gap-1 rounded-lg bg-green-700 px-4 py-2 text-sm font-semibold text-white"><Check className="w-4 h-4" /> Freischalten</button>
                    <button type="button" onClick={() => decide(item, 'reject')} className="inline-flex items-center gap-1 rounded-lg border border-fp-magenta/50 px-4 py-2 text-sm text-fp-magenta-50"><X className="w-4 h-4" /> Ablehnen</button>
                  </div>
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

export default AdminInstitutions
