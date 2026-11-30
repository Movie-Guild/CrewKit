import React from 'react'

// „Wer darf anfragen?“ (2026-11-07, server/core/request_gate.py): Auswahl für Anzeigen zum Verleihen.
// all = jedes angemeldete Mitglied · verified = nur „Ausweis geprüft“ · known = Verbindung, gemeinsames Projekt,
// gleiche Institution oder frühere Ausleihe. Der Server prüft das bei jeder neuen Anfrage.
export const WHO_MAY_REQUEST = [
  ['all', 'Alle Mitglieder', 'Jedes angemeldete Mitglied kann anfragen. Du entscheidest bei jeder Anfrage.'],
  ['verified', 'Nur mit geprüftem Ausweis', 'Nur Mitglieder mit dem Abzeichen „Ausweis geprüft“ können anfragen. Die Prüfung gibt es im Moment nur persönlich, darum haben es erst wenige.'],
  ['known', 'Nur Bekannte', 'Nur wer mit dir verbunden ist, mit dir im Projekt ist, in deiner Institution ist oder schon bei dir geliehen hat.'],
]

export const WHO_MAY_REQUEST_SHORT = { all: 'Alle Mitglieder', verified: 'Nur mit geprüftem Ausweis', known: 'Nur Bekannte' }

// valueEur: Kaufpreis aus dem Formular (nur für den Hinweis bei teuren Geräten)
function WhoMayRequestPicker({ value, onChange, valueEur, name = 'who_may_request' }) {
  const current = WHO_MAY_REQUEST.some(o => o[0] === value) ? value : 'all'
  const expensive = Number(valueEur) >= 1000
  return (
    <fieldset className="mt-4 border-t border-fp-cyan/20 pt-4">
      <legend className="mb-2 text-sm font-medium text-fp-silver">Wer darf anfragen?</legend>
      <div className="space-y-2">
        {WHO_MAY_REQUEST.map(([key, label, text]) => (
          <label key={key} className={`flex cursor-pointer items-start gap-3 rounded-lg border p-3 transition-colors ${
            current === key ? 'border-fp-cyan bg-fp-cyan/10' : 'border-fp-cyan/30 hover:bg-fp-dark-100'}`}>
            <input type="radio" name={name} value={key} checked={current === key} onChange={() => onChange(key)} className="mt-1 accent-fp-cyan" />
            <span className="flex-1">
              <span className="block font-medium text-fp-silver">{label}</span>
              <span className="block text-sm text-fp-silver/60">{text}</span>
            </span>
          </label>
        ))}
      </div>
      {expensive && current === 'all' && (
        <p className="mt-2 text-xs text-fp-amber">Bei teuren Geräten (ab 1.000 €) empfehlen wir „Nur mit geprüftem Ausweis“.</p>
      )}
    </fieldset>
  )
}

export default WhoMayRequestPicker
