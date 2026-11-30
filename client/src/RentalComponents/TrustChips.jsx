import React, { useContext, useEffect, useState } from 'react'
import { BadgeCheck, CalendarClock, HeartHandshake, PackageCheck, FolderKanban, TrendingUp } from 'lucide-react'
import ApiUrlContext from '../Api'

// Vertrauens-Zeile für Verleihende, die eine Anfrage prüfen (2026-11-07, Server: GET /trust-card/<art>/<nr>, routes/rentals.py).
// Kontext-Prinzip wie bei der Zuverlässigkeit: Zahlen und „woher man sich kennt“ nur bei einer Anfrage mit der Person,
// sonst nur das öffentliche Abzeichen und „dabei seit“. Fehlt etwas, wird es weggelassen.
function Chip({ icon: Icon, tone = 'text-fp-silver/70 border-fp-silver/20', children }) {
  return (
    <span className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 text-xs ${tone}`}>
      <Icon className="w-3.5 h-3.5" /> {children}
    </span>
  )
}

function TrustChips({ kind, id, name }) {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)
  useEffect(() => {
    if (!kind || !id) return undefined
    let cancelled = false
    fetch(`${apiUrl}trust-card/${kind}/${id}`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null))
      .then(d => { if (!cancelled) setData(d) })
      .catch(() => {})
    return () => { cancelled = true }
  }, [apiUrl, kind, id])
  if (!data) return null
  const since = data.member_since ? new Date(data.member_since).toLocaleDateString('de-DE', { month: 'long', year: 'numeric' }) : null
  return (
    <div className="mt-3 flex flex-wrap items-center gap-1.5" aria-label={`Vertrauen: ${name || 'Person'}`}>
      {data.verified
        ? <Chip icon={BadgeCheck} tone="text-green-400 border-green-500/30">Ausweis geprüft</Chip>
        : <Chip icon={BadgeCheck} tone="text-fp-silver/60 border-fp-silver/20">Ausweis nicht geprüft</Chip>}
      {typeof data.completed === 'number' && (
        <Chip icon={PackageCheck}>{data.completed === 0 ? 'Noch keine abgeschlossene Ausleihe' : `${data.completed} abgeschlossene ${data.completed === 1 ? 'Ausleihe' : 'Ausleihen'}`}</Chip>
      )}
      {data.level && (
        <Chip icon={TrendingUp} tone={data.level.stage >= 2 ? 'text-green-400 border-green-500/30' : data.level.stage === 1 ? 'text-fp-cyan border-fp-cyan/30' : 'text-fp-amber border-fp-amber/40'}>
          Stufe „{data.level.name}“
        </Chip>
      )}
      {since && <Chip icon={CalendarClock}>Dabei seit {since}</Chip>}
      {data.known_reasons?.length > 0 && (
        <Chip icon={HeartHandshake} tone="text-fp-amber border-fp-amber/40">Ihr kennt euch: {data.known_reasons.join(', ')}</Chip>
      )}
      {data.shared_projects > 0 && (
        <Chip icon={FolderKanban}>{data.shared_projects} gemeinsame{data.shared_projects === 1 ? 's Projekt' : ' Projekte'}</Chip>
      )}
    </div>
  )
}

export default TrustChips
