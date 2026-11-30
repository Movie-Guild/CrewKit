import React from 'react'
import { Package, UserCheck } from 'lucide-react'
import WhoMayRequestPicker from './WhoMayRequestPicker'

// Erste Frage bei Equipment-Anzeigen (2026-11-07): verleihen ODER selbst mitbringen.
// Gemeinsam für „Anzeige aufgeben“ und „Anzeige bearbeiten“. Der Server (core/request_gate.py) setzt es durch:
// „mitbringen“ wird nicht verliehen, Fremde laden die Person stattdessen ins Projekt ein.
// availability_type: '' (noch keine Wahl) | 'freely_rentable' | 'with_owner'
function LendOrBringPicker({ availabilityType, onAvailabilityChange, whoMayRequest, onWhoChange, valueEur, hasOpenRequests = false }) {
  const lend = availabilityType === 'freely_rentable'
  const bring = availabilityType === 'with_owner'
  return (
    <div>
      <p className="mb-2 inline-block text-sm text-fp-silver sm:text-base">Was soll mit dem Gerät passieren? *</p>
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <button type="button" aria-pressed={lend} onClick={() => onAvailabilityChange('freely_rentable')}
          className={`rounded-lg border p-3 text-left transition-colors ${lend ? 'border-fp-cyan bg-fp-cyan/10 text-fp-cyan' : 'border-fp-cyan/30 text-fp-silver hover:bg-fp-dark-100'}`}>
          <div className="flex items-center gap-2 font-medium"><Package className="h-4 w-4" /> Ich verleihe es</div>
          <div className="mt-1 text-xs text-fp-silver/60">Andere Mitglieder können es ausleihen. Du entscheidest bei jeder Anfrage.</div>
        </button>
        <button type="button" aria-pressed={bring} onClick={() => onAvailabilityChange('with_owner')}
          className={`rounded-lg border p-3 text-left transition-colors ${bring ? 'border-fp-amber bg-fp-amber/10 text-fp-amber' : 'border-fp-cyan/30 text-fp-silver hover:bg-fp-dark-100'}`}>
          <div className="flex items-center gap-2 font-medium"><UserCheck className="h-4 w-4" /> Ich bringe es selbst mit</div>
          <div className="mt-1 text-xs text-fp-silver/60">Projekte laden dich samt Gerät ein. Du bedienst es selbst.</div>
        </button>
      </div>
      {lend && <WhoMayRequestPicker value={whoMayRequest} valueEur={valueEur} onChange={onWhoChange} />}
      {/* Verantwortung (Gründer 28.11.2026): beim Mitbringen gibt es keine Leihe -- also auch kein Übergabeprotokoll, keine Kaution, keinen Schadensfall */}
      {bring && (
        <p className="mt-2 text-xs text-fp-silver/75">
          <strong className="text-fp-amber">Die Verantwortung bleibt bei dir:</strong> Transport, Aufbau, Bedienung und Risiko.
          Übergabeprotokoll, Kaution und Schadensfall über CrewKit gibt es dabei nicht.
        </p>
      )}
      {hasOpenRequests && (
        <p className="mt-2 text-xs text-fp-silver/60">Anfragen, die schon laufen, bleiben bestehen. Die Änderung gilt für neue Anfragen.</p>
      )}
    </div>
  )
}

export default LendOrBringPicker
