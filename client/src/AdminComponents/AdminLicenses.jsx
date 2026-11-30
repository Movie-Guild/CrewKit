import React, { useCallback, useContext, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import { BadgeCheck, Check, X, ArrowDownCircle } from 'lucide-react'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'
import { profilePath } from '../utils/links'
import { CaseTimeline } from '../components/CaseTimeline'

// Lizenz-Anfragen von Institutionen (2026-10-20, server routes/orgs.py AdminOrgLicenses). Vorher führte die Glocke in die
// Institution und es gab keinen Ort zum Entscheiden. Jetzt: Wunsch + Auslastung sehen, Rückfrage im Verlauf,
// Freischalten / Ablehnen (Begründung geht an die Institution) und bei bestehender Lizenz Zurückstufen.
const FILTERS = [['open', 'Offene Anfragen'], ['all', 'Alle Institutionen']]

function Usage({ used, limit, label }) {
  const pct = limit ? Math.min(100, Math.round((used / limit) * 100)) : 0
  return (
    <div className="text-xs text-fp-silver/70">
      {label}: <strong className="text-fp-silver">{used}</strong>{limit ? ` / ${limit}` : ''}
      {limit > 0 && <span className="mt-1 block h-1.5 w-full rounded bg-fp-dark-100"><span className={`block h-1.5 rounded ${pct >= 90 ? 'bg-fp-magenta-200' : 'bg-fp-cyan'}`} style={{ width: `${pct}%` }} /></span>}
    </div>
  )
}

function AdminLicenses({ onStatsChange, focusId, onOpen }) {
  const apiUrl = useContext(ApiUrlContext)
  const [filter, setFilter] = useState(focusId ? 'all' : 'open')
  const [items, setItems] = useState([])
  const [notes, setNotes] = useState({})
  const focusRef = useRef(null)

  const load = useCallback(async () => {
    const { ok, data } = await apiRequest(apiUrl, `admin/org-licenses?status=${filter}`)
    setItems(ok && Array.isArray(data) ? data : [])
  }, [apiUrl, filter])
  useEffect(() => { load() }, [load])
  useEffect(() => { if (focusRef.current) focusRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [items, focusId])

  // Doppelklick schickt sonst zwei Entscheidungen (zwei Glocken an die Beteiligten), F47
  const sending = useRef(false)
  const decide = async (item, action) => {
    if (sending.current) return
    sending.current = true
    try { await decideNow(item, action) } finally { sending.current = false }
  }
  const decideNow = async (item, action) => {
    const note = (notes[item.id] || '').trim()
    if (action !== 'approve' && note.length < 10) return toast.error('Bitte kurz begründen (mind. 10 Zeichen) – die Institution bekommt den Text')
    if (action === 'approve' && !window.confirm(`${item.name}: Lizenz ohne Grenzen freischalten?`)) return
    const { ok, data } = await apiRequest(apiUrl, `admin/org-licenses/${item.id}`, 'PATCH', { action, note })
    if (!ok) return toast.error(errorText(data))
    toast.success(action === 'approve' ? 'Freigeschaltet' : action === 'reject' ? 'Abgelehnt' : 'Zurückgestuft')
    setNotes(n => ({ ...n, [item.id]: '' }))
    load()
    onStatsChange && onStatsChange()
  }

  const sorted = focusId ? [...items].sort((a, b) => (b.id === focusId) - (a.id === focusId)) : items
  return (
    <div>
      <h1 className="flex items-center gap-2 text-xl font-bold text-fp-silver md:text-2xl"><BadgeCheck className="h-6 w-6 text-fp-cyan" /> Lizenzen</h1>
      <p className="mt-1 text-sm text-fp-silver/60">Kostenlos: bis 50 Mitglieder und 100 Anzeigen. Die Lizenz hebt die Grenzen auf (Bezahlung kommt mit dem Zahlungssystem).</p>
      <div className="mt-3 flex gap-2">
        {FILTERS.map(([k, l]) => (
          <button key={k} type="button" onClick={() => setFilter(k)}
            className={`rounded-lg border px-3 py-1.5 text-sm ${filter === k ? 'border-fp-cyan/50 bg-fp-cyan/20 text-fp-cyan' : 'border-fp-cyan/20 text-fp-silver/70'}`}>{l}</button>
        ))}
      </div>
      <div className="mt-4 space-y-4">
        {sorted.length === 0 && <p className="text-sm text-fp-silver/60">{filter === 'open' ? 'Keine offenen Anfragen.' : 'Keine Institutionen.'}</p>}
        {sorted.map(item => {
          const open = item.plan !== 'pro' && item.plan_requested_at && !item.plan_review_status
          const focused = item.id === focusId
          return (
            <div key={item.id} ref={focused ? focusRef : null} className={`scroll-mt-32 md:scroll-mt-6 rounded-lg border bg-fp-dark-50 p-4 ${focused ? 'border-fp-cyan' : 'border-fp-cyan/20'}`}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <button type="button" onClick={() => onOpen(item.id)} className="text-left text-lg font-semibold text-fp-silver hover:text-fp-cyan">{item.name}</button>
                  <p className="text-xs text-fp-silver/60">{item.kind_text}{item.city ? ` · ${item.city}` : ''} · Stufe: <strong className={item.plan === 'pro' ? 'text-green-400' : 'text-fp-silver/80'}>{item.plan === 'pro' ? 'Lizenz' : 'kostenlos'}</strong>
                    {item.plan_review_status === 'rejected' && <span className="ml-1 text-fp-magenta-50">· Anfrage abgelehnt</span>}</p>
                </div>
                <Link to={`/org/${item.slug}`} className="text-sm text-fp-cyan">Zum Bereich ›</Link>
              </div>
              <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <Usage used={item.members} limit={item.plan === 'pro' ? 0 : item.limits?.members} label="Mitglieder" />
                <Usage used={item.items} limit={item.plan === 'pro' ? 0 : item.limits?.items} label="Anzeigen" />
                <div className="text-xs text-fp-silver/70">Ansprechpersonen: {item.managers.length ? item.managers.map((m, i) => (
                  <span key={i}>{i > 0 && ', '}<Link to={profilePath(m.type, m.id)} className="text-fp-cyan underline">{m.name}</Link></span>)) : '–'}</div>
              </div>
              {item.plan_request_note && (
                <div className="mt-3 rounded-lg bg-fp-dark-100 p-3 text-sm">
                  <p className="text-xs text-fp-silver/60">Anfrage vom {new Date(item.plan_requested_at).toLocaleDateString('de-DE')}</p>
                  <p className="whitespace-pre-line text-fp-silver/90">{item.plan_request_note}</p>
                </div>
              )}
              {item.plan_review_note && !open && <p className="mt-2 text-xs text-fp-silver/60">Letzte Entscheidung: {item.plan_review_note}</p>}
              <div className="mt-3"><CaseTimeline caseType="org_license" caseId={item.id} onChanged={onStatsChange} compact /></div>
              {(open || item.plan === 'pro') && (
                <div className="mt-3 space-y-2">
                  <textarea aria-label="Begründung" value={notes[item.id] || ''} onChange={(e) => setNotes(n => ({ ...n, [item.id]: e.target.value }))} rows={2} maxLength={1000}
                    placeholder={open ? 'Begründung (bei Ablehnung Pflicht, geht an die Institution)' : 'Begründung fürs Zurückstufen (Pflicht)'}
                    className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan" />
                  <div className="flex flex-wrap gap-2">
                    {open && <button type="button" onClick={() => decide(item, 'approve')} className="inline-flex items-center gap-1 rounded-lg bg-green-700 px-4 py-2 text-sm font-semibold text-white"><Check className="h-4 w-4" /> Freischalten</button>}
                    {open && <button type="button" onClick={() => decide(item, 'reject')} className="inline-flex items-center gap-1 rounded-lg border border-fp-magenta/50 px-4 py-2 text-sm text-fp-magenta-50"><X className="h-4 w-4" /> Ablehnen</button>}
                    {item.plan === 'pro' && <button type="button" onClick={() => decide(item, 'downgrade')} className="inline-flex items-center gap-1 rounded-lg border border-fp-amber/50 px-4 py-2 text-sm text-fp-amber"><ArrowDownCircle className="h-4 w-4" /> Zurück auf kostenlos</button>}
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

export default AdminLicenses
