import React, { useCallback, useContext, useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { ShieldAlert, Handshake } from 'lucide-react'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'
import { CaseThread } from '../components/CaseTimeline'
import { announceRentalsChanged } from './useRentalSummary'
import { imgProps, SIZES } from '../utils/images'

// Schadensfälle einer Ausleihe für die Beteiligten (2026-10-20, Vorbild Airbnb-Konfliktlösung): Status, Meldung, Fotos,
// Verlauf mit der Moderation (dort schreiben beide Seiten – nicht in den allgemeinen Kommentaren) und
// "Wir haben uns geeinigt" (beide bestätigen → Fall erledigt). Vorher sahen Beteiligte ihren Fall nirgends.

const COLORS = {
  reported: 'text-fp-amber', under_review: 'text-fp-cyan', settled: 'text-green-400', confirmed: 'text-fp-magenta-50',
  dismissed: 'text-fp-silver/60', resolved_deposit: 'text-green-400', resolved_insurer: 'text-green-400',
}

function DamageCases({ agreementId, refreshKey }) {
  const apiUrl = useContext(ApiUrlContext)
  const [claims, setClaims] = useState([])
  const load = useCallback(async () => {
    if (!agreementId) return
    const { ok, data } = await apiRequest(apiUrl, `rental/agreements/${agreementId}/damage-claims`)
    setClaims(ok && Array.isArray(data) ? data : [])
  }, [apiUrl, agreementId])
  useEffect(() => { load() }, [load, refreshKey])

  const settle = async (claim, agree) => {
    const { ok, data } = await apiRequest(apiUrl, `damage-claims/${claim.id}/settle`, 'POST', { agree })
    if (!ok) return toast.error(errorText(data))
    toast.success(data.result === 'settled' ? 'Fall erledigt.' : agree ? 'Bestätigt – jetzt fehlt noch die andere Seite' : 'Zurückgenommen')
    announceRentalsChanged()
    load()
  }

  if (claims.length === 0) return null
  return (
    <div className="mt-6 space-y-4">
      {claims.map(c => (
        <div key={c.id} className="rounded-lg border border-fp-magenta/30 bg-fp-dark-50 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <ShieldAlert className="h-5 w-5 text-fp-magenta-50" />
            <h3 className="font-semibold text-fp-silver">Schadensfall</h3>
            <span className={`text-sm font-medium ${COLORS[c.status] || ''}`}>{c.status_text}</span>
            <span className="ml-auto text-xs text-fp-silver/60">gemeldet von {c.reported_by_text} · {new Date(c.created_at).toLocaleDateString('de-DE')}</span>
          </div>
          <p className="mt-2 whitespace-pre-line text-sm text-fp-silver/90">{c.description}</p>
          {c.amount_claimed_cents > 0 && <p className="mt-1 text-xs text-fp-silver/60">Geschätzte Höhe: {(c.amount_claimed_cents / 100).toFixed(2)} €</p>}
          {c.photos.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-2">{c.photos.map(p => (
              <a key={p.id} href={p.url} target="_blank" rel="noreferrer"><img {...imgProps(p.url, SIZES.thumb)} alt="Foto zum Schaden" className="h-20 w-20 rounded-lg object-cover" /></a>))}</div>
          )}
          {c.open ? (
            <div className="mt-3 rounded-lg bg-fp-dark-100 p-3 text-sm">
              <p className="text-fp-silver/80">Klärt den Fall am besten direkt miteinander. Wenn ihr euch einig seid, bestätigt das hier – beide Seiten.
                Die Moderation liest im Verlauf mit und hilft, wenn ihr nicht weiterkommt.</p>
              <p className="mt-1 text-xs text-fp-silver/60">Einigung: Mieter:in {c.settled_user ? '✓' : '–'} · Anbieter:in {c.settled_owner ? '✓' : '–'}</p>
              <button type="button" onClick={() => settle(c, !c.i_agreed)}
                className={`mt-2 inline-flex items-center gap-1.5 rounded-lg px-3 py-2 text-sm font-semibold ${c.i_agreed ? 'border border-fp-silver/30 text-fp-silver/70' : 'bg-green-700 text-white'}`}>
                <Handshake className="h-4 w-4" /> {c.i_agreed ? 'Einigung zurücknehmen' : 'Wir haben uns geeinigt'}
              </button>
            </div>
          ) : (
            c.resolution_text && <p className="mt-3 rounded-lg bg-fp-dark-100 p-3 text-sm text-fp-silver/80">Ergebnis: {c.resolution_text}</p>
          )}
          <CaseThread caseType="damage_claim" caseId={c.id} title="Verlauf (ihr beide + Moderation)" emptyText="Noch keine Nachrichten." className="mt-3" />
        </div>
      ))}
    </div>
  )
}

export default DamageCases
