import React, { useState } from 'react'
import { UserCheck, X } from 'lucide-react'

// Hinweis in „Meine Anzeigen“ (2026-11-07): Alle bisherigen Anzeigen stehen auf „zum Ausleihen“, weil die Wahl „Ich bringe es
// selbst mit“ früher tief im Formular steckte. Erscheint nur, wenn es Equipment zum Ausleihen gibt und noch kein Gerät
// „mitbringen“ steht; schließbar (nur in diesem Browser gemerkt).
const KEY = 'crewkit_bring_hint_closed'

function BringHintBanner({ listings }) {
  const [closed, setClosed] = useState(() => { try { return localStorage.getItem(KEY) === '1' } catch { return false } })
  const equipment = (listings || []).filter(e => (e.listing_type || 'equipment') === 'equipment' && (e.intent || 'offer') !== 'request' && e.is_active !== false)
  if (closed || !equipment.length || equipment.some(e => e.availability_type === 'with_owner')) return null
  const close = () => { setClosed(true); try { localStorage.setItem(KEY, '1') } catch { /* privates Fenster: nur diesmal */ } }
  return (
    <div className="m-4 flex items-start gap-3 rounded-lg border border-fp-amber/30 bg-fp-amber/10 p-3 text-sm" role="note">
      <UserCheck className="mt-0.5 h-5 w-5 shrink-0 text-fp-amber" aria-hidden="true" />
      <p className="flex-1 text-fp-silver/85">
        <strong className="text-fp-amber">Nicht alles muss verliehen werden.</strong> Unter „Bearbeiten“ lässt sich jede Anzeige auf
        „Ich bringe es selbst mit“ stellen. Projekte laden dich dann samt Gerät ein.
      </p>
      <button type="button" onClick={close} aria-label="Hinweis schließen" className="shrink-0 rounded p-1 text-fp-silver/60 hover:text-fp-silver">
        <X className="h-4 w-4" />
      </button>
    </div>
  )
}

export default BringHintBanner
