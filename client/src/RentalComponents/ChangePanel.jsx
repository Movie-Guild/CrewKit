import React, { useContext, useState } from 'react'
import { toast } from 'react-toastify'
import { History, Pencil } from 'lucide-react'
import ApiUrlContext from '../Api'
import { startMoment } from './CancelDialog'
import { getCookie } from '../utils/apiRequest'
import { depositText, formatCents } from '../utils/rentalPolicy'

// Ausleihe ändern (2026-10-05): Zeitraum und Anzahl. Vor der Zusage ändert die Mieterin
// direkt; danach ist es ein Vorschlag, dem die andere Seite ausdrücklich zustimmen muss.
// Der Verlauf zeigt jede Änderung mit ursprünglichen Werten und Zeitpunkt.

const isoDay = (v) => {
  const d = new Date(v)
  if (isNaN(d)) return ''
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
const todayIso = () => isoDay(new Date())
const deDay = (v) => {
  const d = new Date(v)
  return isNaN(d) ? '?' : d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' })
}
const deTime = (v) => {
  const d = new Date(v)
  return isNaN(d) ? '' : d.toLocaleString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) + ' Uhr'
}

function describe(c) {
  const parts = []
  if (c.kind === 'terms') {   // Wert/Kaution ändern (2026-11-21)
    if (c.new_deposit_cents !== c.old_deposit_cents) parts.push(`Kaution ${depositText(c.old_deposit_cents)} → ${depositText(c.new_deposit_cents)}`)
    if (c.new_value_cents !== c.old_value_cents) parts.push(`Wert ${c.old_value_cents == null ? 'nicht festgelegt' : formatCents(c.old_value_cents)} → ${formatCents(c.new_value_cents)}`)
    return parts.join(', ') || 'keine Änderung'
  }
  if (isoDay(c.old_start) !== isoDay(c.new_start) || isoDay(c.old_end) !== isoDay(c.new_end)) {
    parts.push(`Zeitraum ${deDay(c.old_start)}–${deDay(c.old_end)} → ${deDay(c.new_start)}–${deDay(c.new_end)}`)
  }
  if (c.new_quantity && c.new_quantity !== c.old_quantity) parts.push(`Anzahl ${c.old_quantity} → ${c.new_quantity}`)
  return parts.join(', ') || 'keine Änderung'
}

const STATUS = {
  applied: 'direkt geändert (vor der Zusage)',
  accepted: 'angenommen',
  declined: 'abgelehnt',
  withdrawn: 'zurückgezogen',
  pending: 'wartet auf Antwort',
}

function ChangePanel({ agreement, side, otherName, isPlace, onChanged }) {
  const apiUrl = useContext(ApiUrlContext)
  const [open, setOpen] = useState(false)
  const [start, setStart] = useState(isoDay(agreement.rental_start_date))
  const [end, setEnd] = useState(isoDay(agreement.rental_end_date))
  const [quantity, setQuantity] = useState(agreement.cart_item?.quantity || 1)
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)

  const changes = agreement.changes || []
  const pending = changes.find(c => c.status === 'pending')
  const history = changes.filter(c => c.status !== 'pending')
  const editableStatus = ['in-progress', 'both-accepted', 'active'].includes(agreement.agreement_status)
    && !agreement.user_return_confirmed && !agreement.owner_return_confirmed
  const started = startMoment(agreement) && new Date() >= startMoment(agreement)
  const direct = agreement.agreement_status === 'in-progress' && agreement.owner_decision === 'pending' && side === 'user'
  const name = otherName || 'die andere Seite'

  const call = async (url, body) => {
    setBusy(true)
    try {
      const r = await fetch(`${apiUrl}${url}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify(body),
      })
      const data = await r.json().catch(() => ({}))
      if (!r.ok) {
        toast.error(data.error || 'Das hat nicht geklappt', { autoClose: 5000 })
        return null
      }
      onChanged && onChanged()
      return data
    } finally {
      setBusy(false)
    }
  }

  const propose = async () => {
    const data = await call(`rental/agreements/${agreement.id}/changes`, { start, end, quantity, note })
    if (data) {
      toast.success(data.applied ? `Anfrage geändert – ${name} bekommt Bescheid.` : `Vorschlag gesendet – ${name} muss zustimmen.`, { autoClose: 5000 })
      setOpen(false)
      setNote('')
    }
  }

  const answer = async (action) => {
    const data = await call(`rental/changes/${pending.id}`, { action })
    if (data) {
      toast.success(action === 'accept' ? 'Änderung angenommen' : action === 'decline' ? 'Änderung abgelehnt – es bleibt wie vereinbart' : 'Vorschlag zurückgezogen', { autoClose: 4000 })
    }
  }

  if (!editableStatus && !history.length) return null

  return (
    <div className="mt-4 rounded-lg border border-fp-cyan/20 bg-fp-dark p-4 text-sm">
      {pending && (
        <div className="mb-3 rounded-lg border border-fp-amber/40 bg-fp-amber/10 p-3">
          <p className="font-semibold text-fp-amber">
            {pending.kind === 'terms'
              ? (pending.proposed_by === side ? 'Dein Vorschlag zu Kaution/Wert wartet auf Antwort' : `${name} schlägt vor, Kaution/Wert zu ändern`)
              : (pending.proposed_by === side ? 'Dein Änderungsvorschlag wartet auf Antwort' : `${name} schlägt eine Änderung vor`)}
          </p>
          <p className="mt-1 text-fp-silver/80">{describe(pending)}</p>
          {pending.kind === 'terms' && <p className="mt-1 text-xs text-fp-silver/60">Die Kaution war ein Vorschlag von CrewKit. Ihr klärt sie direkt; CrewKit zieht nichts ein.</p>}
          {pending.note && <p className="mt-1 text-fp-silver/60 italic">„{pending.note}“</p>}
          <div className="mt-2 flex flex-wrap gap-2">
            {pending.proposed_by === side ? (
              <button type="button" disabled={busy} onClick={() => answer('withdraw')}
                className="px-3 py-1.5 rounded-lg border border-fp-cyan/30 text-fp-silver text-xs">Zurückziehen</button>
            ) : (
              <>
                <button type="button" disabled={busy} onClick={() => answer('accept')}
                  className="px-3 py-1.5 rounded-lg bg-fp-amber text-fp-dark text-xs font-medium hover:bg-fp-cyan">Annehmen</button>
                <button type="button" disabled={busy} onClick={() => answer('decline')}
                  className="px-3 py-1.5 rounded-lg border border-fp-magenta/50 text-fp-magenta-50 text-xs">Ablehnen</button>
              </>
            )}
          </div>
        </div>
      )}

      {editableStatus && !pending && !open && (
        <button type="button" onClick={() => setOpen(true)} className="flex items-center gap-1.5 text-fp-cyan hover:text-fp-amber">
          <Pencil className="w-4 h-4" /> {direct ? 'Anfrage ändern' : started ? 'Rückgabe verschieben vorschlagen' : isPlace ? 'Änderung vorschlagen (Zeitraum)' : 'Änderung vorschlagen (Zeitraum/Anzahl)'}
        </button>
      )}

      {open && (
        <div className="space-y-3">
          <p className="text-fp-silver/70">
            {direct ? `${name} hat noch nicht geantwortet – deine Änderung gilt sofort.` : `${name} muss der Änderung zustimmen. Bis dahin bleibt alles wie vereinbart.`}
          </p>
          <div className="grid grid-cols-2 gap-3">
            <label className="text-fp-silver/70">Von
              <input type="date" value={start} min={todayIso()} onChange={(e) => { setStart(e.target.value); if (end && e.target.value > end) setEnd(e.target.value) }} disabled={started}
                className="mt-1 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-2 py-1.5 text-fp-silver disabled:opacity-50" />
            </label>
            <label className="text-fp-silver/70">Bis
              <input type="date" value={end} min={start || todayIso()} onChange={(e) => setEnd(e.target.value)}
                className="mt-1 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-2 py-1.5 text-fp-silver" />
            </label>
          </div>
          {!isPlace && (
            <label className="block text-fp-silver/70">Anzahl
              <input type="number" min="1" value={quantity} disabled={started}
                onChange={(e) => setQuantity(Math.max(1, parseInt(e.target.value, 10) || 1))}
                className="mt-1 w-24 rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-2 py-1.5 text-fp-silver disabled:opacity-50" />
            </label>
          )}
          {!direct && (
            <label className="block text-fp-silver/70">Nachricht an {name} (optional)
              <input type="text" value={note} maxLength={500} onChange={(e) => setNote(e.target.value)}
                className="mt-1 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-2 py-1.5 text-fp-silver" />
            </label>
          )}
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={busy} onClick={propose}
              className="px-4 py-2 rounded-lg bg-fp-amber text-fp-dark text-sm font-medium hover:bg-fp-cyan disabled:opacity-50">
              {direct ? 'Änderung speichern' : 'Vorschlag senden'}
            </button>
            <button type="button" onClick={() => setOpen(false)} className="px-4 py-2 rounded-lg border border-fp-cyan/30 text-fp-silver text-sm">Abbrechen</button>
          </div>
        </div>
      )}

      {history.length > 0 && (
        <div className="mt-3">
          <p className="flex items-center gap-1.5 text-xs uppercase tracking-wide text-fp-silver/60"><History className="w-3.5 h-3.5" /> Verlauf</p>
          <ul className="mt-1.5 space-y-1 text-xs text-fp-silver/70">
            {history.map(c => (
              <li key={c.id}>
                {deTime(c.decided_at || c.created_at)}: {describe(c)} – {STATUS[c.status] || c.status}
                {/* „von X“ meint, wer vorgeschlagen hat – nicht, wer angenommen hat (las sich vorher so) */}
                {' '}({c.status === 'applied' ? 'geändert' : 'Vorschlag'} {c.proposed_by === side ? 'von dir' : `von ${name}`})
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}

export default ChangePanel
