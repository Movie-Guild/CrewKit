import React, { useState } from 'react'
import { centsToField, fieldToEuro, formatCents } from '../utils/rentalPolicy'

// Beim Zusagen Wert und Kaution festhalten (Paket 3, B4, 2026-11-07, Server: PATCH /rental/agreements/<id> mit agreed_value /
// agreed_deposit in Euro). Vorgeschlagen werden Zeitwert und die bisherige Kaution-Empfehlung (policy.*_suggestion_cents).
// Leere Kaution = nicht festgelegt, 0 = keine Kaution. Die Mieter:in quittiert beides mit ihrer verbindlichen Bestätigung.
// 2026-11-21: Wert und Kaution sind ein VORSCHLAG von CrewKit; beide Seiten können sie später gemeinsam ändern oder weglassen (TermsChangeDialog).
const toText = centsToField
const toNumber = fieldToEuro

function AcceptTermsDialog({ policy, isPlace = false, busy, onConfirm, onClose }) {
  const [value, setValue] = useState(isPlace ? '' : toText(policy?.value_suggestion_cents))
  const [deposit, setDeposit] = useState(toText(policy?.deposit_suggestion_cents))
  const v = toNumber(value)
  const d = toNumber(deposit)
  let problem = ''
  if ((v != null && (!Number.isFinite(v) || v < 0)) || (d != null && (!Number.isFinite(d) || d < 0))) problem = 'Bitte nur Zahlen eingeben (zum Beispiel 120 oder 49,50).'
  else if (v != null && d != null && d > v) problem = 'Die Kaution darf nicht höher sein als der Wert.'
  const submit = (e) => {
    e.preventDefault()
    if (problem || busy) return
    onConfirm({ ...(v != null ? { agreed_value: v } : {}), ...(d != null ? { agreed_deposit: d } : {}) })
  }
  const field = 'w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan'
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-fp-dark/80 p-4" onClick={onClose}>
      <form role="dialog" aria-modal="true" aria-label="Wert und Kaution festhalten" onSubmit={submit} onClick={(e) => e.stopPropagation()}
        className="w-full max-w-md rounded-lg border border-fp-cyan/30 bg-fp-dark-50 p-6 shadow-xl">
        <h3 className="text-lg font-semibold text-fp-silver">Annehmen: Wert und Kaution festhalten</h3>
        <p className="mt-1 text-sm text-fp-silver/70">
          Der Wert ist die Grundlage, falls etwas kaputtgeht oder verloren geht. Die andere Seite bestätigt ihn mit ihrer verbindlichen Bestätigung.
          Die Kaution klärt ihr direkt (bar oder per Überweisung) – CrewKit zieht nichts ein.
        </p>
        <div className="mt-3 rounded-lg border border-fp-amber/40 bg-fp-amber/10 p-3 text-sm text-fp-silver" data-testid="crewkit-suggestion">
          <p className="font-semibold text-fp-amber">Vorschlag von CrewKit</p>
          <p className="mt-1">
            {!isPlace && policy?.value_suggestion_cents > 0 && <>Wert {formatCents(policy.value_suggestion_cents)} (Zeitwert)</>}
            {!isPlace && policy?.value_suggestion_cents > 0 && policy?.deposit_suggestion_cents > 0 && ' · '}
            {policy?.deposit_suggestion_cents > 0 ? <>Kaution {formatCents(policy.deposit_suggestion_cents)} (10 % des Zeitwerts)</> : (isPlace || !(policy?.value_suggestion_cents > 0)) && 'Für diese Anzeige gibt es keinen Vorschlag.'}
          </p>
          {/* Ohne Vorschlag stand hier „Das ist nur ein Vorschlag“ direkt unter „keinen Vorschlag“ (28.11.2026) */}
          <p className="mt-1 text-fp-silver/75">
            {(policy?.deposit_suggestion_cents > 0 || (!isPlace && policy?.value_suggestion_cents > 0)) ? 'Das ist nur ein Vorschlag. Du kannst beides ändern oder die Kaution weglassen. ' : 'Trag Wert und Kaution selbst ein oder lass sie leer. '}
            Später geht das nur noch, wenn beide zustimmen.
          </p>
          <div className="mt-2 flex flex-wrap gap-2">
            {policy?.deposit_suggestion_cents > 0 && (
              <button type="button" onClick={() => setDeposit(toText(policy.deposit_suggestion_cents))} className="rounded-lg border border-fp-cyan/30 px-3 py-1.5 text-xs text-fp-silver hover:border-fp-cyan">Vorschlag übernehmen</button>
            )}
            <button type="button" onClick={() => setDeposit('0')} className="rounded-lg border border-fp-cyan/30 px-3 py-1.5 text-xs text-fp-silver hover:border-fp-cyan">Keine Kaution</button>
          </div>
        </div>
        <div className={`mt-4 grid gap-3 ${isPlace ? 'grid-cols-1' : 'grid-cols-2'}`}>
          {!isPlace && (
            <label className="text-sm text-fp-silver">
              Wert des Geräts (€)
              <input inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} placeholder="z. B. 1200" className={`mt-1 ${field}`} />
            </label>
          )}
          <label className="text-sm text-fp-silver">
            Kaution (€)
            <input inputMode="decimal" value={deposit} onChange={(e) => setDeposit(e.target.value)} placeholder="leer = offen, 0 = keine" className={`mt-1 ${field}`} />
          </label>
        </div>
        {problem && <p role="alert" className="mt-2 text-sm text-fp-magenta-50">{problem}</p>}
        <p className="mt-3 text-xs text-fp-silver/60">Tipp: Lass dir bei der Übergabe den Ausweis zeigen und den Übergabe-Code der anderen Seite nennen.</p>
        <div className="mt-5 flex justify-end gap-3">
          <button type="button" onClick={onClose} className="rounded-lg border border-fp-cyan/30 px-4 py-2 text-sm text-fp-silver">Abbrechen</button>
          <button type="submit" disabled={!!problem || busy} className="rounded-lg bg-fp-cyan px-4 py-2 text-sm font-semibold text-fp-dark hover:bg-fp-amber disabled:opacity-50">Annehmen</button>
        </div>
      </form>
    </div>
  )
}

export default AcceptTermsDialog
