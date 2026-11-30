import React, { useCallback, useContext, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import { ShieldAlert, ChevronDown, Clock, Image as ImageIcon, ExternalLink } from 'lucide-react'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'
import { profilePath } from '../utils/links'
import { CaseTimeline } from '../components/CaseTimeline'
import { imgProps, SIZES } from '../utils/images'

// Schadensfälle (2026-10-20, server core/damage_cases.py). Ablauf wie Airbnb-Konfliktlösung: Beteiligte schreiben im Fall
// und können sich einigen; die Moderation sieht Namen, Ausleihe, Zustandsberichte (Übergabe/Rückgabe) und Fotos, fragt
// im Verlauf nach und entscheidet mit Begründung an beide. Kaution/Versicherung nur, wenn eine Kaution reserviert ist.

const STATUS_COLORS = {
  reported: 'bg-fp-amber/20 text-fp-amber border-fp-amber/30',
  under_review: 'bg-fp-cyan/20 text-fp-cyan border-fp-cyan/30',
  settled: 'bg-green-500/20 text-green-400 border-green-500/30',
  confirmed: 'bg-fp-magenta/20 text-fp-magenta-50 border-fp-magenta/30',
  resolved_deposit: 'bg-green-500/20 text-green-400 border-green-500/30',
  resolved_insurer: 'bg-green-500/20 text-green-400 border-green-500/30',
  dismissed: 'bg-fp-silver/10 text-fp-silver/60 border-fp-silver/20',
}
const TABS = [['open', 'Offen'], ['all', 'Alle'], ['settled', 'Geeinigt'], ['confirmed', 'Bestätigt'], ['dismissed', 'Abgelehnt']]
const fmt = (iso) => (iso ? new Date(iso).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '')

function Person({ p, role }) {
  if (!p) return null
  const to = profilePath(p.type, p.id)
  return <span>{role}: {to ? <Link to={to} className="text-fp-cyan">{p.name}</Link> : p.name}</span>
}

function ClaimBody({ claim, onDone, onStatsChange }) {
  const apiUrl = useContext(ApiUrlContext)
  const [text, setText] = useState('')
  const [amount, setAmount] = useState('')
  // Doppelklick schickt sonst zwei Entscheidungen (zwei Glocken an die Beteiligten), F47
  const sending = useRef(false)
  const act = async (status) => {
    if (sending.current) return
    sending.current = true
    try { await actNow(status) } finally { sending.current = false }
  }
  const actNow = async (status) => {
    if (status !== 'under_review' && text.trim().length < 10) return toast.error('Bitte begründen (mind. 10 Zeichen) – beide Seiten bekommen den Text')
    const body = { status, resolution_notes: text, deposit_amount_applied_cents: Math.round(parseFloat(amount || 0) * 100) }
    const { ok, data } = await apiRequest(apiUrl, `admin/damage_claims/${claim.id}`, 'PATCH', body)
    if (!ok) return toast.error(errorText(data))
    toast.success(status === 'under_review' ? 'Prüfung gestartet – beide Seiten wissen Bescheid' : `Fall: ${data.status_text}`)
    setText('')
    onDone()
    onStatsChange && onStatsChange()
  }
  const ag = claim.agreement || {}
  return (
    <div className="space-y-4 border-t border-fp-cyan/10 p-4">
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-fp-silver/80">
        <Person p={claim.renter} role="Mieter:in" />
        <Person p={claim.owner} role="Anbieter:in" />
        {claim.equipment && <Link to={`/equipment/${claim.equipment.id}`} className="text-fp-cyan">{claim.equipment.name}</Link>}
        <Link to={`/admin/agreements/${claim.agreement_id}`} className="inline-flex items-center gap-1 text-fp-cyan">Ausleihe ansehen <ExternalLink className="h-3 w-3" /></Link>
      </div>
      <p className="text-xs text-fp-silver/60">Ausleihe: {ag.status}{ag.returned ? ' · Rückgabe von beiden bestätigt' : ' · Rückgabe noch offen'}
        {claim.deposit_possible ? ` · Kaution reserviert: ${((ag.deposit_amount_cents || 0) / 100).toFixed(2)} €` : ' · keine Kaution (Beta)'}
        {` · Einigung: Mieter:in ${claim.settled_user ? '✓' : '–'}, Anbieter:in ${claim.settled_owner ? '✓' : '–'}`}</p>
      <div>
        <h4 className="mb-1 text-xs font-semibold text-fp-silver/70">Meldung ({claim.reported_by_text}, {fmt(claim.created_at)})</h4>
        <p className="whitespace-pre-line text-sm text-fp-silver">{claim.description}</p>
        {claim.amount_claimed_cents > 0 && <p className="mt-1 text-xs text-fp-silver/60">Geschätzt: {(claim.amount_claimed_cents / 100).toFixed(2)} €</p>}
      </div>
      {claim.photos.length > 0 && (
        <div>
          <h4 className="mb-2 flex items-center gap-1 text-xs font-semibold text-fp-silver/70"><ImageIcon className="h-3.5 w-3.5" /> Fotos zur Meldung</h4>
          <div className="flex flex-wrap gap-2">{claim.photos.map(p => (
            <a key={p.id} href={p.url} target="_blank" rel="noreferrer"><img {...imgProps(p.url, SIZES.thumb)} alt={p.phase === 'before' ? 'vorher' : 'nachher'} className="h-24 w-24 rounded-lg border border-fp-cyan/20 object-cover" /></a>))}</div>
        </div>
      )}
      <div>
        <h4 className="mb-2 text-xs font-semibold text-fp-silver/70">Zustandsberichte der Ausleihe</h4>
        {claim.condition_reports.length === 0 ? <p className="text-xs text-fp-silver/60">Keine – bei Übergabe/Rückgabe wurden keine Zustandsfotos gemacht.</p> : (
          <ul className="space-y-2">{claim.condition_reports.map((r, i) => (
            <li key={i} className="rounded-lg bg-fp-dark-100 p-2 text-xs text-fp-silver/80">
              <strong>{r.phase === 'pickup' ? 'Übergabe' : 'Rückgabe'}</strong> von {r.created_by} · {fmt(r.created_at)} · {r.status === 'confirmed' ? 'bestätigt' : r.status === 'disputed' ? 'angefochten' : 'unbestätigt'}
              {r.notes && <p className="mt-1">{r.notes}</p>}
              {r.dispute_notes && <p className="mt-1 text-fp-magenta-50">Einwand: {r.dispute_notes}</p>}
              {r.photos.length > 0 && <div className="mt-1 flex flex-wrap gap-1">{r.photos.map(u => <a key={u} href={u} target="_blank" rel="noreferrer"><img {...imgProps(u, SIZES.thumb)} alt="" className="h-16 w-16 rounded object-cover" /></a>)}</div>}
            </li>))}</ul>
        )}
      </div>
      <CaseTimeline caseType="damage_claim" caseId={claim.id} onChanged={onStatsChange} />
      {claim.open ? (
        <div className="space-y-2 rounded-lg border border-fp-cyan/10 p-3">
          <h4 className="text-xs font-semibold text-fp-silver/70">Entscheidung</h4>
          {claim.status === 'reported' && (
            <button type="button" onClick={() => act('under_review')} className="rounded-lg border border-fp-cyan/40 px-3 py-1.5 text-xs text-fp-cyan">Prüfung starten (beide Seiten bekommen Bescheid)</button>
          )}
          <textarea aria-label="Begründung" value={text} onChange={(e) => setText(e.target.value)} rows={2} maxLength={1500}
            placeholder="Begründung – geht an beide Seiten (Pflicht beim Abschluss)"
            className="w-full rounded-lg border border-fp-cyan/20 bg-fp-dark px-3 py-2 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan" />
          {claim.deposit_possible && (
            <label className="block text-xs text-fp-silver/70">Aus der Kaution einbehalten (€)
              <input type="number" min="0" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} className="ml-2 w-32 rounded border border-fp-cyan/20 bg-fp-dark px-2 py-1 text-sm text-fp-silver" />
            </label>
          )}
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={() => act('confirmed')} className="rounded-lg border border-fp-magenta/40 bg-fp-magenta/15 px-3 py-1.5 text-xs text-fp-magenta-50">Schaden bestätigt (Eintrag bei der Anzeige)</button>
            <button type="button" onClick={() => act('settled')} className="rounded-lg border border-green-500/40 px-3 py-1.5 text-xs text-green-400">Geeinigt</button>
            <button type="button" onClick={() => act('dismissed')} className="rounded-lg border border-fp-silver/20 px-3 py-1.5 text-xs text-fp-silver/70">Abgelehnt (kein Schaden nachweisbar)</button>
            {claim.deposit_possible && <button type="button" onClick={() => act('resolved_deposit')} className="rounded-lg border border-fp-amber/40 px-3 py-1.5 text-xs text-fp-amber">Über Kaution lösen</button>}
          </div>
        </div>
      ) : (
        <p className="border-t border-fp-cyan/10 pt-3 text-xs text-fp-silver/60">Abgeschlossen {fmt(claim.resolved_at)} – {claim.resolution_text}</p>
      )}
    </div>
  )
}

function AdminDamageClaims({ onStatsChange, focusId, onOpen }) {
  const apiUrl = useContext(ApiUrlContext)
  const [filter, setFilter] = useState(focusId ? 'all' : 'open')
  const [claims, setClaims] = useState([])
  const [expandedId, setExpandedId] = useState(focusId)
  const focusRef = useRef(null)

  const load = useCallback(async () => {
    const { ok, data } = await apiRequest(apiUrl, `admin/damage_claims?status=${filter}`)
    setClaims(ok && Array.isArray(data) ? data : [])
  }, [apiUrl, filter])
  useEffect(() => { load() }, [load])
  useEffect(() => { if (focusId) setExpandedId(focusId) }, [focusId])
  useEffect(() => { if (focusRef.current) focusRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' }) }, [claims, focusId])

  return (
    <div>
      <h2 className="mb-4 flex items-center gap-2 text-xl font-bold text-fp-silver md:text-2xl"><ShieldAlert className="h-6 w-6 text-fp-amber" /> Schadensfälle</h2>
      <div className="no-scrollbar mb-4 flex gap-2 overflow-x-auto">
        {TABS.map(([key, label]) => (
          <button key={key} type="button" onClick={() => setFilter(key)}
            className={`shrink-0 rounded-lg px-3 py-1.5 text-sm ${filter === key ? 'border border-fp-cyan/30 bg-fp-cyan/20 text-fp-cyan' : 'border border-fp-cyan/10 bg-fp-dark-50 text-fp-silver/70'}`}>{label}</button>
        ))}
      </div>
      {claims.length === 0 ? <div className="py-12 text-center text-fp-silver/60">Keine Schadensfälle.</div> : (
        <div className="space-y-3">
          {claims.map(claim => {
            const open = expandedId === claim.id
            return (
              <div key={claim.id} ref={claim.id === focusId ? focusRef : null} className={`scroll-mt-32 md:scroll-mt-6 overflow-hidden rounded-lg border bg-fp-dark-50 ${claim.id === focusId ? 'border-fp-cyan' : 'border-fp-cyan/20'}`}>
                <button type="button" className="flex w-full items-center gap-3 p-4 text-left hover:bg-fp-dark-100"
                  onClick={() => { setExpandedId(open ? null : claim.id); if (!open && onOpen) onOpen(claim.id) }}>
                  <ShieldAlert className="h-5 w-5 shrink-0 text-fp-silver/60" />
                  <span className="min-w-0 flex-1">
                    <span className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-medium text-fp-silver">{claim.equipment?.name || `Ausleihe #${claim.agreement_id}`}</span>
                      <span className={`rounded-full border px-2 py-0.5 text-xs ${STATUS_COLORS[claim.status] || ''}`}>{claim.status_text}</span>
                      {claim.waiting_on === 'parties' && <span className="text-xs text-fp-amber">wartet auf Antwort</span>}
                    </span>
                    <span className="mt-1 flex flex-wrap items-center gap-1 text-xs text-fp-silver/60">
                      <Clock className="h-3 w-3" /> {fmt(claim.created_at)} · gemeldet von {claim.reported_by_text}
                      {claim.assigned_admin_name ? ` · zuständig: ${claim.assigned_admin_name}` : ''}
                    </span>
                  </span>
                  <ChevronDown className={`h-4 w-4 text-fp-silver/60 transition-transform ${open ? 'rotate-180' : ''}`} />
                </button>
                {open && <ClaimBody claim={claim} onDone={load} onStatsChange={onStatsChange} />}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default AdminDamageClaims
