import React, { useCallback, useContext, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import { Globe2, Check, X } from 'lucide-react'
import ApiUrlContext from '../Api'
import { authFetch } from '../utils/authFetch'
import { getCookie } from '../utils/apiRequest'
import { CaseTimeline } from '../components/CaseTimeline'
import { imgProps, SIZES } from '../utils/images'

// Vorgeschlagene Community-Drehorte prüfen (2026-10-19, server routes/community.py AdminCommunityRequests).
// Prüfen: wirklich öffentlich (kein Privatgrund, kein Naturschutzgebiet mit Wegegebot)? Sagt die Quelle
// (Stadt/Betreiber) das, was in den Regeln steht? Annehmen macht Adresse + Pin öffentlich.

const STATUS = { pending: ['offen', 'text-fp-amber'], rejected: ['abgelehnt', 'text-fp-magenta-50'], approved: ['angenommen', 'text-green-400'] }

export default function AdminCommunityRequests({ onStatsChange, focusId, onOpen }) {
  const apiUrl = useContext(ApiUrlContext)
  const [all, setAll] = useState(!!focusId)
  const [items, setItems] = useState([])
  const [notes, setNotes] = useState({})
  const focusRef = useRef(null)
  const load = useCallback(() => {
    authFetch(`${apiUrl}admin/community-requests?status=${all ? 'all' : 'pending'}`).then(r => (r.ok ? r.json() : [])).then(d => setItems(Array.isArray(d) ? d : [])).catch(() => setItems([]))
  }, [apiUrl, all])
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
    if (action === 'reject' && note.length < 10) { toast.error('Bitte kurz begründen (mind. 10 Zeichen)'); return }
    const r = await authFetch(`${apiUrl}admin/community-requests/${item.id}`, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      body: JSON.stringify({ action, note }),
    })
    const data = await r.json().catch(() => ({}))
    if (!r.ok) { toast.error(data.error || 'Hat nicht geklappt'); return }
    toast.success(action === 'approve' ? 'Ist jetzt Community-Drehort' : 'Abgelehnt')
    load()
    onStatsChange && onStatsChange()
  }

  return (
    <div>
      <h1 className="flex items-center gap-2 text-xl font-bold text-fp-silver md:text-2xl"><Globe2 className="w-6 h-6 text-fp-cyan" /> Community-Orte</h1>
      <p className="mt-1 text-sm text-fp-silver/60">Vorschläge, eigene Drehorte öffentlich zu machen. Prüfen: öffentlich zugänglich (kein Privatgrund, kein Naturschutzgebiet mit Wegegebot)? Bestätigt die Quelle die Regeln? Annehmen macht Adresse und Pin öffentlich.</p>
      <div className="mt-3 flex gap-2">
        {[[false, 'Offen'], [true, 'Alle']].map(([v, l]) => (
          <button key={l} type="button" onClick={() => setAll(v)} className={`rounded-lg border px-3 py-1.5 text-sm ${all === v ? 'border-fp-cyan/50 bg-fp-cyan/20 text-fp-cyan' : 'border-fp-cyan/20 text-fp-silver/70'}`}>{l}</button>
        ))}
      </div>
      <div className="mt-4 space-y-4">
        {items.length === 0 && <p className="text-sm text-fp-silver/60">Keine offenen Vorschläge.</p>}
        {(focusId ? [...items].sort((a, b) => (b.id === focusId) - (a.id === focusId)) : items).map(item => (
          <div key={item.id} ref={item.id === focusId ? focusRef : null} className={`scroll-mt-32 md:scroll-mt-6 rounded-lg border bg-fp-dark-50 p-4 text-sm md:p-5 ${item.id === focusId ? 'border-fp-cyan' : 'border-fp-cyan/20'}`}>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <button type="button" onClick={() => onOpen && onOpen(item.id)} className="text-left text-lg font-semibold text-fp-silver hover:text-fp-cyan">{item.name}</button>
                {STATUS[item.status] && <span className={`ml-2 text-xs ${STATUS[item.status][1]}`}>{STATUS[item.status][0]}</span>}
                <Link to={`/equipment/${item.id}`} className="ml-2 text-xs text-fp-cyan">Anzeige ›</Link>
                <p className="text-xs text-fp-silver/60">{[item.address, `${item.postal_code || ''} ${item.city || ''}`.trim(), item.state].filter(Boolean).join(', ')} · von {item.owner?.name}</p>
              </div>
              {item.image && <img {...imgProps(item.image, SIZES.thumb)} alt="" className="h-16 w-24 rounded object-cover" />}
            </div>
            <p className="mt-3 text-xs text-fp-silver/60">Ohne Genehmigung erlaubt (Angabe der Person)</p>
            <p className="whitespace-pre-line text-fp-silver/80">{item.permit_rules}</p>
            <p className="mt-2 text-xs text-fp-silver/60">Quellen</p>
            <ul className="list-disc pl-5">
              {(item.sources || '').split('\n').filter(Boolean).map(src => (
                <li key={src} className="break-all">{/^https:\/\//.test(src) ? <a href={src} target="_blank" rel="noopener noreferrer nofollow" className="text-fp-cyan">{src}</a> : src}</li>
              ))}
            </ul>
            {item.decision_note && <p className="mt-2 text-xs text-fp-silver/60">Entscheidung: {item.decision_note}</p>}
            <div className="mt-3"><CaseTimeline caseType="community_request" caseId={item.id} onChanged={onStatsChange} compact /></div>
            {item.status === 'pending' && (<>
              <textarea aria-label="Begründung" value={notes[item.id] || ''} onChange={(e) => setNotes(n => ({ ...n, [item.id]: e.target.value }))} rows={2} maxLength={1000}
                placeholder="Begründung der Entscheidung (bei Ablehnung Pflicht, geht an die Person)"
                className="mt-3 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan" />
              <div className="mt-2 flex gap-2">
                <button type="button" onClick={() => decide(item, 'approve')} className="inline-flex items-center gap-1 rounded-lg bg-green-700 px-4 py-2 font-semibold text-white"><Check className="w-4 h-4" /> Annehmen</button>
                <button type="button" onClick={() => decide(item, 'reject')} className="inline-flex items-center gap-1 rounded-lg border border-fp-magenta/50 px-4 py-2 text-fp-magenta-50"><X className="w-4 h-4" /> Ablehnen</button>
              </div>
            </>)}
          </div>
        ))}
      </div>
    </div>
  )
}
