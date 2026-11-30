import React, { useState } from 'react'
import { Pencil } from 'lucide-react'
import { formatCents } from '../utils/rentalPolicy'
import TermsChangeDialog from './TermsChangeDialog'

// „Vereinbart: Wert … · Kaution …“ (Paket 3, B4, 2026-11-07): was die Verleih-Seite beim Zusagen festgehalten hat.
// Die Mieter:in quittiert es mit ihrer verbindlichen Bestätigung. Die Kaution klären beide direkt – CrewKit zieht nichts ein.
// 2026-11-21: Die Kaution ist ein VORSCHLAG von CrewKit. Hier steht, ob die Vereinbarung ihm folgt, und – wenn eine Ausleihe übergeben ist –
// der Knopf „Kaution ändern oder weglassen“ (Vorschlag, die andere Seite muss zustimmen: Server RentalChange kind „terms“).
// Gezeigt wird nur, was festgehalten ist; bei Studios und Drehorten gibt es keinen Geräte-Wert und keinen Vorschlag.
function TermsLine({ policy, className = '', agreement = null, side = 'user', otherName = '', isPlace = false, onChanged }) {
  const [open, setOpen] = useState(false)
  const value = policy?.agreed_value_cents
  const deposit = policy?.agreed_deposit_cents
  const suggestion = policy?.deposit_suggestion_cents > 0 ? policy.deposit_suggestion_cents : null
  const hasTerms = value != null || deposit != null
  if (!hasTerms && suggestion == null) return null

  const depositLine = deposit == null ? 'Kaution nicht festgelegt' : deposit === 0 ? 'keine Kaution' : `Kaution ${formatCents(deposit)}`

  let origin = ''
  if (suggestion != null && deposit != null) {
    if (deposit === suggestion) origin = `Die Kaution ist der Vorschlag von CrewKit (${formatCents(suggestion)}, 10 % des Zeitwerts).`
    else if (deposit === 0) origin = `Ihr habt keine Kaution vereinbart. Der Vorschlag von CrewKit war ${formatCents(suggestion)}.`
    else origin = `Die Kaution weicht vom Vorschlag von CrewKit ab (${formatCents(suggestion)}).`
  } else if (suggestion != null) {
    origin = `Vorschlag von CrewKit für die Kaution: ${formatCents(suggestion)} (10 % des Zeitwerts). Die Verleih-Seite legt sie beim Zusagen fest.`
  }

  const status = agreement?.agreement_status
  const accepted = status === 'both-accepted' || status === 'active' || (status === 'in-progress' && agreement?.owner_decision === 'accept')
  const returning = agreement?.user_return_confirmed || agreement?.owner_return_confirmed
  const pending = (agreement?.changes || []).some((c) => c.status === 'pending')
  const canPropose = Boolean(agreement) && hasTerms && accepted && !returning

  return (
    <div className={`rounded-lg border border-fp-cyan/20 bg-fp-dark p-3 text-sm text-fp-silver/80 ${className}`} data-testid="terms-line">
      <p>
        <strong className="text-fp-silver">{hasTerms ? 'Vereinbart:' : 'Kaution:'}</strong>{' '}
        {hasTerms ? [value != null ? `Wert ${formatCents(value)}` : null, depositLine].filter(Boolean).join(' · ') : 'noch nicht festgelegt'}
      </p>
      {origin && <p className="mt-1 text-xs text-fp-silver/70">{origin}</p>}
      <p className="mt-1 text-xs text-fp-silver/60">
        {value != null && 'Der Wert ist die Grundlage, falls etwas kaputtgeht oder verloren geht. '}
        Die Kaution klärt ihr direkt – CrewKit zieht nichts ein. Ändern oder weglassen geht, wenn beide zustimmen.
      </p>
      {canPropose && !pending && (
        <button type="button" onClick={() => setOpen(true)} className="mt-2 flex items-center gap-1.5 text-xs text-fp-cyan hover:text-fp-amber">
          <Pencil className="h-3.5 w-3.5" aria-hidden="true" /> Kaution ändern oder weglassen
        </button>
      )}
      {canPropose && pending && <p className="mt-2 text-xs text-fp-amber">Es gibt schon einen offenen Änderungsvorschlag (siehe unten). Erst beantworten oder zurückziehen.</p>}
      {open && (
        <TermsChangeDialog agreement={agreement} policy={policy} side={side} otherName={otherName} isPlace={isPlace}
          onClose={() => setOpen(false)} onSent={() => { setOpen(false); onChanged && onChanged() }} />
      )}
    </div>
  )
}

export default TermsLine
