import React, { useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Users } from 'lucide-react'
import ApiUrlContext from '../Api'
import Avatar from '../components/Avatar'

// "Wer ist schon dabei?" (30.10.2026): zeigt Gaesten NUR Mitglieder, die das selbst im Profil eingeschaltet haben (Opt-in, Standard aus).
// Pro Person nur Vorname, erster Buchstabe des Nachnamens, Beruf, Stadt, Faehigkeiten, eigenes Foto -- keine Nummer, kein Link zum Profil.
// Server: GET /community/preview (core/guest_preview.py). Ohne Eintraege bleibt der Block unsichtbar.
function GuestPreview() {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)

  useEffect(() => {
    let alive = true
    fetch(`${apiUrl}community/preview`)
      .then(r => (r.ok ? r.json() : null))
      .then(d => { if (alive) setData(d) })
      .catch(() => {})
    return () => { alive = false }
  }, [apiUrl])

  if (!data || !data.mitglieder || data.mitglieder.length === 0) return null

  return (
    <section className="px-4 py-8 md:py-14" aria-labelledby="wer-ist-dabei">
      <div className="max-w-6xl mx-auto">
        <h2 id="wer-ist-dabei" className="text-2xl md:text-3xl font-bold text-fp-silver mb-2 flex items-center gap-2">
          <Users className="w-7 h-7 text-fp-amber" aria-hidden="true" /> Wer ist schon dabei?
        </h2>
        <p className="text-fp-silver/75 mb-5 md:mb-8">
          {data.anzahl ? `Über ${data.anzahl} Mitglieder. ` : ''}Diese Leute zeigen sich freiwillig – nur mit Vornamen, Beruf und Stadt.
        </p>
        <ul className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 md:gap-4">
          {data.mitglieder.map((m, i) => (
            <li key={i} className="flex items-center gap-3 rounded-lg bg-fp-dark-50 border border-fp-cyan/20 p-4">
              <Avatar src={m.bild} size="w-14 h-14" iconSize="w-6 h-6" />
              <div className="min-w-0">
                <p className="font-semibold text-fp-silver truncate">{m.vorname}{m.nachname_anfang ? ` ${m.nachname_anfang}.` : ''}</p>
                {(m.beruf || m.ort) && <p className="text-sm text-fp-silver/75 truncate">{[m.beruf, m.ort].filter(Boolean).join(' · ')}</p>}
                {m.faehigkeiten.length > 0 && <p className="text-xs text-fp-cyan/80 truncate">{m.faehigkeiten.join(' · ')}</p>}
              </div>
            </li>
          ))}
        </ul>
        <div className="mt-5">
          <Link to="/signup" className="text-fp-cyan underline underline-offset-2">Auch dabei sein – kostenlos mitmachen</Link>
          <p className="mt-1 text-xs text-fp-silver/60">Du entscheidest selbst, ob du hier erscheinst: Profil bearbeiten → „In der Vorschau für Gäste auf der Startseite zeigen“.</p>
        </div>
      </div>
    </section>
  )
}

export default GuestPreview
