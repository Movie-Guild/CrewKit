import React, { useContext, useState } from 'react'
import { toast } from 'react-toastify'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'
import { centsToField, fieldToEuro, formatCents } from '../utils/rentalPolicy'

// Kaution oder Wert ändern/weglassen (2026-11-21, Wunsch des Gründers): Die Kaution ist ein Vorschlag von CrewKit. Nach der Zusage lässt sie sich nur
// noch ändern oder weglassen, wenn BEIDE zustimmen: eine Seite schlägt vor (POST /rental/agreements/<id>/changes mit kind „terms“), die andere
// nimmt an oder lehnt ab (ChangePanel). Bis dahin bleibt alles wie vereinbart. CrewKit zieht nichts ein.
function TermsChangeDialog({ agreement, policy, otherName, isPlace = false, onClose, onSent }) {
  const apiUrl = useContext(ApiUrlContext)
  const currentDeposit = policy?.agreed_deposit_cents
  const currentValue = policy?.agreed_value_cents
  const suggestion = policy?.deposit_suggestion_cents > 0 ? policy.deposit_suggestion_cents : null
  const [deposit, setDeposit] = useState(currentDeposit === 0 ? '0' : centsToField(currentDeposit))
  const [value, setValue] = useState(centsToField(currentValue))
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const name = otherName || 'Die andere Seite'

  const d = fieldToEuro(deposit)
  const v = fieldToEuro(value)
  const newDeposit = d == null ? currentDeposit : Math.round(d * 100)
  const newValue = v == null ? currentValue : Math.round(v * 100)
  let problem = ''
  if ((d != null && (!Number.isFinite(d) || d < 0)) || (v != null && (!Number.isFinite(v) || v < 0))) problem = 'Bitte nur Zahlen eingeben (zum Beispiel 120 oder 49,50).'
  else if (newDeposit != null && newValue != null && newDeposit > newValue) problem = 'Die Kaution darf nicht höher sein als der Wert.'
  else if (newDeposit === currentDeposit && newValue === currentValue) problem = 'Das ist noch keine Änderung.'

  const submit = async (e) => {
    e.preventDefault()
    if (problem || busy) return
    setBusy(true)
    const body = { kind: 'terms', ...(d != null ? { agreed_deposit: d } : {}), ...(!isPlace && v != null ? { agreed_value: v } : {}), ...(note.trim() ? { note: note.trim() } : {}) }
    const { ok, data } = await apiRequest(apiUrl, `rental/agreements/${agreement.id}/changes`, 'POST', body)
    setBusy(false)
    if (!ok) { toast.error(errorText(data), { autoClose: 5000 }); return }
    toast.success(`Vorschlag gesendet – ${name} muss zustimmen.`, { autoClose: 5000 })
    onSent && onSent()
  }

  const field = 'w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan'
  const chip = 'rounded-lg border border-fp-cyan/30 px-3 py-1.5 text-xs text-fp-silver hover:border-fp-cyan'
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-fp-dark/80 p-4" onClick={onClose}>
      <form role="dialog" aria-modal="true" aria-label="Kaution oder Wert ändern" onSubmit={submit} onClick={(e) => e.stopPropagation()}
        className="max-h-[90vh] w-full max-w-md overflow-y-auto rounded-lg border border-fp-cyan/30 bg-fp-dark-50 p-6 shadow-xl">
        <h3 className="text-lg font-semibold text-fp-silver">Kaution oder Wert ändern</h3>
        <p className="mt-1 text-sm text-fp-silver/70">
          {suggestion != null
            ? <>Die Kaution war ein <strong>Vorschlag von CrewKit</strong> ({formatCents(suggestion)}, 10 % des Zeitwerts). </>
            : <>Die Kaution ist ein Vorschlag, den ihr gemeinsam festlegt. </>}
          Ihr könnt sie ändern oder ganz weglassen – {name} muss zustimmen. Bis dahin bleibt alles wie vereinbart. CrewKit zieht nichts ein; ihr klärt die Kaution direkt.
        </p>
        <div className="mt-4 space-y-3">
          <label className="block text-sm text-fp-silver">
            Kaution (€)
            <input inputMode="decimal" value={deposit} onChange={(e) => setDeposit(e.target.value)} placeholder="0 = keine Kaution" className={`mt-1 ${field}`} />
          </label>
          <div className="flex flex-wrap gap-2">
            {suggestion != null && <button type="button" onClick={() => setDeposit(centsToField(suggestion))} className={chip}>Vorschlag von CrewKit ({formatCents(suggestion)})</button>}
            <button type="button" onClick={() => setDeposit('0')} className={chip}>Keine Kaution</button>
          </div>
          {!isPlace && (
            <label className="block text-sm text-fp-silver">
              Wert des Geräts (€)
              <input inputMode="decimal" value={value} onChange={(e) => setValue(e.target.value)} placeholder="z. B. 1200" className={`mt-1 ${field}`} />
            </label>
          )}
          <label className="block text-sm text-fp-silver">
            Nachricht an {name} (optional)
            <input type="text" value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} className={`mt-1 ${field}`} />
          </label>
        </div>
        {problem && <p role="alert" className="mt-3 text-sm text-fp-magenta-50">{problem}</p>}
        <div className="mt-5 flex justify-end gap-3">
          <button type="button" onClick={onClose} className="rounded-lg border border-fp-cyan/30 px-4 py-2 text-sm text-fp-silver">Abbrechen</button>
          <button type="submit" disabled={!!problem || busy} className="rounded-lg bg-fp-cyan px-4 py-2 text-sm font-semibold text-fp-dark hover:bg-fp-amber disabled:opacity-50">Vorschlag senden</button>
        </div>
      </form>
    </div>
  )
}

export default TermsChangeDialog
