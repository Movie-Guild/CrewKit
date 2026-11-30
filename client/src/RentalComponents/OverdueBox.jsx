import React, { useContext, useState } from 'react'
import { toast } from 'react-toastify'
import { AlarmClock } from 'lucide-react'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'

// Überfällige Rückgabe (Paket 3, B7, 2026-11-07, Server: core/return_overdue.py): ab dem Tag NACH dem letzten Ausleihtag.
// Die Verleih-Seite kann sie melden (die Mieter:in bekommt Bescheid, die Moderation einen Fall, zählt in „Pünktlichkeit“).
const deDate = (v) => {
  const d = new Date(v)
  return isNaN(d) ? '' : d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

function OverdueBox({ agreement, side, other, onChanged }) {
  const apiUrl = useContext(ApiUrlContext)
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  const a = agreement
  if (!a || a.agreement_status !== 'active' || (a.user_return_confirmed && a.owner_return_confirmed)) return null
  const end = new Date(`${String(a.rental_end_date || a.rental_start_date || '').slice(0, 10)}T00:00:00`)
  const today = new Date(); today.setHours(0, 0, 0, 0)
  const late = isNaN(end) ? 0 : Math.round((today - end) / 86400000)
  if (late < 1) return null
  const days = `${late} ${late === 1 ? 'Tag' : 'Tagen'}`
  const report = async () => {
    setBusy(true)
    const { ok, data } = await apiRequest(apiUrl, `rental/agreements/${a.id}/overdue`, 'POST', {})
    setBusy(false)
    if (!ok) { toast.error(errorText(data), { autoClose: 5000 }); return }
    toast.success('Gemeldet: die Mieter:in und die Moderation wissen Bescheid.', { autoClose: 5000 })
    setAsking(false)
    onChanged && onChanged()
  }
  return (
    <div className="mt-4 rounded-lg border border-fp-amber/40 bg-fp-amber/10 p-3 text-sm" role="note">
      <p className="flex items-center gap-2 font-semibold text-fp-amber"><AlarmClock className="h-4 w-4" /> Rückgabe seit {days} fällig</p>
      {a.overdue_reported_at ? (
        <p className="mt-1 text-fp-silver/80">
          {side === 'owner'
            ? `Du hast die Rückgabe am ${deDate(a.overdue_reported_at)} als überfällig gemeldet. Sobald ${other} das Gerät zurückgibt, bestätigt ihr die Rückgabe.`
            : `${other} hat die Rückgabe am ${deDate(a.overdue_reported_at)} als überfällig gemeldet. Bitte gib das Gerät zurück und bestätigt die Rückgabe. Stimmt das nicht? Schreib im Chat oder nutze „Problem melden“.`}
        </p>
      ) : side === 'owner' && a.handed_over_at ? (
        <>
          <p className="mt-1 text-fp-silver/80">
            Sprich zuerst mit {other}. Klappt es nicht, kannst du die Rückgabe als überfällig melden: {other} bekommt Bescheid, die Moderation sieht den Fall,
            und es zählt in der „Pünktlichkeit“.
          </p>
          {asking ? (
            <div className="mt-2 flex flex-wrap gap-2">
              <button type="button" disabled={busy} onClick={report} className="rounded-lg bg-fp-amber px-3 py-1.5 text-sm font-semibold text-fp-dark hover:bg-fp-cyan disabled:opacity-50">Ja, jetzt melden</button>
              <button type="button" onClick={() => setAsking(false)} className="rounded-lg border border-fp-cyan/30 px-3 py-1.5 text-sm text-fp-silver">Abbrechen</button>
            </div>
          ) : (
            <button type="button" onClick={() => setAsking(true)} className="mt-2 rounded-lg border border-fp-amber/50 px-3 py-1.5 text-sm text-fp-amber hover:bg-fp-amber/10">Rückgabe überfällig melden</button>
          )}
        </>
      ) : (
        <p className="mt-1 text-fp-silver/80">
          {side === 'owner'
            ? 'Es ist nicht vermerkt, dass das Gerät übergeben wurde. Bestätige zuerst die Übergabe, dann kannst du die Rückgabe melden.'
            : `Bitte gib das Gerät an ${other} zurück und bestätigt die Rückgabe in CrewKit. Habt ihr etwas anderes abgesprochen, schreib es im Chat.`}
        </p>
      )}
    </div>
  )
}

export default OverdueBox
