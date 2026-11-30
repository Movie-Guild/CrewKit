import React, { useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Info, Trophy, X } from 'lucide-react'
import ApiUrlContext from '../Api'
import Avatar from './Avatar'
import { profilePath } from '../utils/links'

// Ranglisten je Person (2026-10-28, Entscheidung Gründer: Anreiz zum Verleihen und für gute Beiträge, nur für Angemeldete).
// Server: routes/skills.py RegionalRankingsResource, Berechnung nachts core/maintenance.regional_rankings_rows.
// Wer nicht teilnehmen will: Profil -> „Nicht an öffentlichen Auszeichnungen und Ranglisten teilnehmen“ (awards_opt_out).

// Wie server core/rentals.py (bei bestätigter Ausleihe) und routes/reviews.py vergeben -- bei Änderung dort hier anpassen
export const POINTS_TEXT = [
  ['Etwas verliehen (bestätigte Ausleihe)', 10],
  ['… und kostenlos verliehen, zusätzlich', 20],
  ['Etwas ausgeliehen (bestätigte Ausleihe)', 5],
  ['Gute Bewertung bekommen', 15],
  ['Bewertung abgegeben', 2],
]

// Kleines Erklär-Fenster (Wanderpokale, Ranglisten) -- schließt per Hintergrund, X oder Escape
export function InfoSheet({ title, children, onClose, actions }) {
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="fixed inset-0 z-[60] bg-fp-dark/80 flex items-end sm:items-center justify-center px-3 pb-3 sm:pb-0" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md max-h-[85vh] overflow-y-auto rounded-xl border border-fp-amber/40 bg-fp-dark-50 p-5 shadow-xl text-fp-silver">
        <div className="flex items-start justify-between gap-3">
          <h3 className="text-lg font-semibold">{title}</h3>
          <button type="button" onClick={onClose} aria-label="Schließen" className="-m-1 p-1 text-fp-silver/60 hover:text-fp-silver"><X className="w-5 h-5" /></button>
        </div>
        <div className="mt-3 space-y-2 text-sm text-fp-silver/80">{children}</div>
        {actions && <div className="mt-5 flex flex-wrap justify-end gap-2">{actions}</div>}
      </div>
    </div>
  )
}

export function OptOutHint() {
  return (
    <p className="text-xs text-fp-silver/60">
      Du willst nicht auftauchen? Im Profil unter „Benachrichtigungen &amp; Teilnahme“ den Schalter „Nicht an öffentlichen
      Auszeichnungen und Ranglisten teilnehmen“ setzen – das gilt sofort für Pokale und Ranglisten.
    </p>
  )
}

export function RankingsInfo({ onClose }) {
  return (
    <InfoSheet title="So funktionieren die Ranglisten" onClose={onClose}>
      <p>Für Aktivität auf CrewKit gibt es Punkte. Nutzer- und Anbieter-Konto einer Person zählen zusammen.</p>
      <ul className="space-y-1">
        {POINTS_TEXT.map(([label, pts]) => (
          <li key={label} className="flex justify-between gap-3"><span>{label}</span><span className="text-fp-amber">+{pts}</span></li>
        ))}
      </ul>
      <p>Die Ranglisten (Stadt und Bundesland laut Profil) werden jede Nacht neu berechnet.</p>
      <p><strong>Wer sieht sie?</strong> Nur angemeldete Mitglieder, mit Name und Profilbild. Gäste und Suchmaschinen nicht.</p>
      <OptOutHint />
    </InfoSheet>
  )
}

export default function RankingsPage({ embedded = false }) {
  const apiUrl = useContext(ApiUrlContext)
  const [type, setType] = useState('city')
  const [region, setRegion] = useState('')
  const [data, setData] = useState(null)
  const [info, setInfo] = useState(false)
  useEffect(() => {
    const qs = new URLSearchParams({ region_type: type, ...(region ? { region_name: region } : {}) })
    fetch(`${apiUrl}rankings?${qs}`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null)).then(setData).catch(() => setData(null))
  }, [apiUrl, type, region])
  const options = data?.regions?.[type] || []
  return (
    <section className={embedded ? 'max-w-3xl px-3 py-4 md:px-8 md:py-6 text-fp-silver' : 'mx-auto max-w-3xl px-4 py-6 md:py-10 text-fp-silver'}>
      {!embedded && <h1 className="flex items-center gap-2 text-2xl font-semibold"><Trophy className="w-6 h-6 text-fp-amber" /> Ranglisten</h1>}
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {[['city', 'Stadt'], ['state', 'Bundesland']].map(([k, label]) => (
          <button key={k} type="button" aria-pressed={type === k} onClick={() => { setType(k); setRegion('') }}
            className={`rounded-lg border px-3 py-1.5 text-sm ${type === k ? 'border-fp-cyan bg-fp-cyan/10 text-fp-cyan' : 'border-fp-silver/30 text-fp-silver/70'}`}>{label}</button>
        ))}
        <select value={data?.region_name || ''} onChange={(e) => setRegion(e.target.value)} aria-label={type === 'city' ? 'Stadt wählen' : 'Bundesland wählen'}
          className="min-w-0 flex-1 rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-1.5 text-sm text-fp-silver outline-none focus:border-fp-cyan">
          {!data?.region_name && <option value="">Bitte wählen</option>}
          {data?.region_name && !options.some(o => o.name === data.region_name) && <option value={data.region_name}>{data.region_name}</option>}
          {options.map(o => <option key={o.name} value={o.name}>{o.name} ({o.count})</option>)}
        </select>
        <button type="button" onClick={() => setInfo(true)} className="inline-flex items-center gap-1 text-sm text-fp-cyan"><Info className="w-4 h-4" /> Wie funktioniert das?</button>
      </div>
      {data?.opted_out && <p className="mt-3 rounded-lg border border-fp-silver/20 bg-fp-dark-50 px-3 py-2 text-xs text-fp-silver/70">Du nimmst nicht teil (Schalter im Profil) – du siehst die Ranglisten, tauchst aber selbst nicht auf.</p>}
      {data?.me && <p className="mt-3 text-sm">Dein Platz in {data.region_name}: <strong className="text-fp-amber">{data.me.rank}.</strong> mit {data.me.score} Punkten</p>}
      <ol className="mt-4 space-y-2">
        {(data?.rows || []).map(r => {
          const path = profilePath(r.person.type, r.person.id)
          return (
            <li key={`${r.person.type}-${r.person.id}`} className={`flex items-center gap-3 rounded-lg border px-3 py-2 ${r.is_me ? 'border-fp-amber/50 bg-fp-amber/5' : 'border-fp-cyan/15 bg-fp-dark-50'}`}>
              <span className={`w-8 shrink-0 text-center text-sm font-semibold ${r.rank <= 3 ? 'text-fp-amber' : 'text-fp-silver/60'}`}>{r.rank}.</span>
              <Avatar src={r.person.profileImage} size="h-9 w-9" iconSize="w-4 h-4" className="border" />
              <Link to={path || '#'} className="min-w-0 flex-1 truncate text-sm hover:text-fp-cyan">{r.person.firstName} {r.person.lastName}{r.is_me ? ' (du)' : ''}</Link>
              <span className="shrink-0 text-sm text-fp-silver/70">{r.score} P.</span>
            </li>
          )
        })}
        {data && data.region_name && !(data.rows || []).length && <li className="text-sm text-fp-silver/60">Noch niemand mit Punkten in {data.region_name}.</li>}
        {data && !data.region_name && <li className="text-sm text-fp-silver/60">Wähle oben eine Stadt oder ein Bundesland – oder trag deinen Ort im Profil ein.</li>}
      </ol>
      {info && <RankingsInfo onClose={() => setInfo(false)} />}
    </section>
  )
}
