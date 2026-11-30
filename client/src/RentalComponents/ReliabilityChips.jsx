import React, { useContext, useEffect, useState } from 'react'
import { ShieldCheck, Clock, CalendarX, Wrench } from 'lucide-react'
import ApiUrlContext from '../Api'

// Zuverlässigkeit einer Person als Ausleih-Partner:in (2026-10-05, server/core/reliability.py).
// Nur für angemeldete Mitglieder (der Server antwortet sonst mit 401 -> nichts anzeigen).
// as: 'renter' (Mieter:in: Absagen, Rückgabe, Schäden) | 'owner' (Verleiher:in: Absagen, Übergabe)
//     | 'both' (Profil: beide Rollen, nur wo es schon Ausleihen gibt)
const TONE = {
  nie: 'text-green-400 border-green-500/30', immer: 'text-green-400 border-green-500/30',
  selten: 'text-fp-cyan border-fp-cyan/30', meist: 'text-fp-cyan border-fp-cyan/30',
  manchmal: 'text-fp-amber border-fp-amber/40',
  oft: 'text-fp-magenta-50 border-fp-magenta/40', oft_nicht: 'text-fp-magenta-50 border-fp-magenta/40',
  neu: 'text-fp-silver/60 border-fp-silver/20',
}

function Chip({ icon: Icon, level, children }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs ${TONE[level] || TONE.neu}`}>
      <Icon className="w-3.5 h-3.5" /> {children}
    </span>
  )
}

function SideChips({ data, role }) {
  if (!data) return null
  // Profil-Sicht (scope 'positive', Kontext-Prinzip): fehlende Punkte sind einfach weggelassen
  return (
    <>
      {data.cancel && <Chip icon={CalendarX} level={data.cancel.level}>{data.cancel.text}</Chip>}
      {data.punctual && <Chip icon={Clock} level={data.punctual.level}>{data.punctual.text}</Chip>}
      {role === 'renter' && data.damage_text && (
        <Chip icon={Wrench} level={data.damages > 0 ? (data.damages > 1 ? 'oft' : 'manchmal') : 'nie'}>{data.damage_text}</Chip>
      )}
    </>
  )
}

const SCOPE_NOTE = {
  positive: 'nur Positives – Kritisches sieht nur, wer eine Anfrage mit der Person hat',
  related: 'volle Sicht, weil ihr eine Anfrage oder Ausleihe miteinander habt',
  self: 'so sehen dich Personen, mit denen du eine Anfrage hast – alle anderen sehen nur Positives',
  admin: 'volle Sicht (Moderation)',
}

function Events({ events }) {
  if (!events?.length) return null
  return (
    <ul className="mt-1 space-y-1 text-xs text-fp-silver/70">
      {events.slice(0, 5).map(e => (
        <li key={`${e.agreement_id}-${e.side}`} className="rounded border border-fp-silver/10 bg-fp-dark px-2 py-1">
          <span className="text-fp-amber">{e.kinds.join(', ')}</span>
          {e.date && <span className="text-fp-silver/55"> · {new Date(e.date).toLocaleDateString('de-DE')}</span>}
          {e.objected && <span className="text-fp-cyan"> · Widerspruch läuft</span>}
          {e.statement && <span className="block italic text-fp-silver/60">Stellungnahme: „{e.statement}“</span>}
        </li>
      ))}
    </ul>
  )
}

function ReliabilityChips({ kind, id, as = 'both', title = 'Zuverlässigkeit' }) {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)

  useEffect(() => {
    if (!kind || !id) return undefined
    let cancelled = false
    fetch(`${apiUrl}reliability/${kind}/${id}`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null))
      .then(d => { if (!cancelled) setData(d) })
      .catch(() => {})
    return () => { cancelled = true }
  }, [apiUrl, kind, id])

  if (!data) return null
  const showRenter = as === 'renter' || (as === 'both' && data.as_renter?.rentals > 0)
  const showOwner = as === 'owner' || (as === 'both' && data.as_owner?.rentals > 0)
  if (!showRenter && !showOwner) {
    return as === 'both' ? (
      <p className="text-xs text-fp-silver/60 flex items-center gap-1"><ShieldCheck className="w-3.5 h-3.5" /> {title}: noch keine Ausleihen</p>
    ) : null
  }
  return (
    <div className="space-y-1.5">
      <p className="text-xs uppercase tracking-wide text-fp-silver/60 flex items-center gap-1">
        <ShieldCheck className="w-3.5 h-3.5" /> {title}
      </p>
      {/* Hinweis in eigener Zeile (2026-10-21): stand am Handy als schmale Spalte neben der Überschrift */}
      <p className="text-xs text-fp-silver/60">Letzte 2 Jahre, {SCOPE_NOTE[data.relation === 'other' ? 'positive' : data.relation] || 'nur für Mitglieder'}.</p>
      {showRenter && (
        <div className="flex flex-wrap gap-1.5">
          {as === 'both' && <span className="text-xs text-fp-silver/60 mr-1">Als Mieter:in ({data.as_renter.rentals}):</span>}
          <SideChips data={data.as_renter} role="renter" />
        </div>
      )}
      {showOwner && (
        <div className="flex flex-wrap gap-1.5">
          {as === 'both' && <span className="text-xs text-fp-silver/60 mr-1">Als Verleiher:in ({data.as_owner.rentals}):</span>}
          <SideChips data={data.as_owner} role="owner" />
        </div>
      )}
      {data.scope === 'full' && <Events events={data.events} />}
    </div>
  )
}

export default ReliabilityChips
