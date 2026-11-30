import React, { useContext, useEffect, useState } from 'react'
import { useParams, Link } from 'react-router'
import { toast } from 'react-toastify'
import ApiUrlContext from '../Api'
import { UserSessionContext } from './SessionContext'
import { getCookie } from '../utils/apiRequest'

// Zustimmung der Eltern (2026-10-06, server/core/age.py + routes/parental.py).

// Seite /eltern/:token -- ohne Login, aus der E-Mail an die Eltern
export function ParentalConsentPage() {
  const { token } = useParams()
  const apiUrl = useContext(ApiUrlContext)
  const [info, setInfo] = useState(null)
  const [error, setError] = useState(null)
  const [liability, setLiability] = useState(false)
  const [done, setDone] = useState(null)
  useEffect(() => {
    fetch(`${apiUrl}parental-consent/${token}`).then(async r => {
      const d = await r.json().catch(() => ({}))
      if (!r.ok) throw new Error(d.error || 'Link ungültig')
      setInfo(d)
    }).catch(err => setError(err.message))
  }, [apiUrl, token])
  const answer = async (decision) => {
    const r = await fetch(`${apiUrl}parental-consent/${token}`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ decision, accept_liability: liability }),
    })
    const d = await r.json().catch(() => ({}))
    if (!r.ok) { toast.error(d.error || 'Hat nicht geklappt'); return }
    setDone(d.status)
  }
  const name = info?.child_first_name || 'Ihr Kind'
  return (
    <section className="mx-auto max-w-2xl px-4 py-12 text-fp-silver">
      <h1 className="ck-pixelschrift text-2xl font-semibold">Zustimmung der Eltern</h1>
      {error && <p className="mt-6 text-fp-magenta-50">{error}</p>}
      {info && !done && info.status !== 'pending' && <p className="mt-6">Diese Anfrage wurde schon beantwortet ({info.status === 'confirmed' ? 'zugestimmt' : 'abgelehnt'}).</p>}
      {info && !done && info.status === 'pending' && (
        <div className="mt-6 space-y-4 text-sm leading-relaxed text-fp-silver/85">
          {info.scope === 'account' ? (
            <>
              <p><strong>{name}</strong> ({info.child_age} Jahre) möchte CrewKit nutzen – eine Plattform, auf der Film-Begeisterte gemeinsam Projekte machen und Equipment teilen.</p>
              <p>Mit Ihrer Zustimmung kann {name} ein Profil haben, Nachrichten schreiben und bei Projekten mitmachen.
                {info.child_age < 16
                  ? ` Ausleihen kann ${name} bis 16 nicht selbst – das machen Sie bei Bedarf.`
                  : ` Ab 16 kann ${name} kostenlose Angebote bis 500 € Wert ausleihen. Jede Ausleihe bestätigen Sie vorher per E-Mail.`}
              </p>
            </>
          ) : (
            <>
              <p><strong>{name}</strong> möchte kostenlos ausleihen: <strong>{info.rental?.label}</strong> ({info.rental?.start} – {info.rental?.end}){info.rental?.value_eur ? `, Wert ca. ${Math.round(info.rental.value_eur)} €` : ''}.</p>
              <p>Bitte sprechen Sie Übergabe und Rückgabe mit Ihrem Kind ab.</p>
            </>
          )}
          <label className="flex items-start gap-2 rounded-lg border border-fp-amber/30 bg-fp-amber/5 p-3 cursor-pointer">
            <input type="checkbox" checked={liability} onChange={(e) => setLiability(e.target.checked)} className="mt-0.5 w-4 h-4 accent-fp-cyan" />
            <span>Ich bin sorgeberechtigt. Ich weiß, dass bei Ausleihen Schäden entstehen können, und übernehme für Ausleihen meines Kindes die Verantwortung gegenüber der verleihenden Person (siehe <Link to="/terms/and/conditions" className="text-fp-cyan">AGB</Link>).</span>
          </label>
          <div className="flex flex-wrap gap-3">
            <button type="button" onClick={() => answer('confirm')} disabled={!liability} className="rounded-lg bg-fp-amber px-4 py-2 font-medium text-fp-dark disabled:opacity-50">Zustimmen</button>
            <button type="button" onClick={() => answer('decline')} className="rounded-lg border border-fp-magenta/40 px-4 py-2 text-fp-magenta-50">Ablehnen</button>
          </div>
          <p className="text-xs text-fp-silver/60">Sie können Ihre Zustimmung jederzeit über das Kontaktformular widerrufen.</p>
        </div>
      )}
      {done && <p className="mt-6">{done === 'confirmed' ? 'Danke! Ihre Zustimmung ist gespeichert.' : 'Sie haben abgelehnt. Wir geben Ihrem Kind Bescheid.'}</p>}
    </section>
  )
}

// Hinweis für Minderjährige ohne Zustimmung (mit „E-Mail erneut senden“)
export function ParentalConsentBanner() {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser } = UserSessionContext()
  const [state, setState] = useState(null)
  const [email, setEmail] = useState('')
  useEffect(() => {
    if (!currentUser?.id) { setState(null); return }
    fetch(`${apiUrl}my/parental-consent`, { credentials: 'include' }).then(r => (r.ok ? r.json() : null)).then(setState).catch(() => {})
  }, [apiUrl, currentUser?.id])
  if (!state?.missing) return null
  const resend = async () => {
    const r = await fetch(`${apiUrl}my/parental-consent`, {
      method: 'POST', credentials: 'include',
      headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
      body: JSON.stringify({ parent_email: email }),
    })
    const d = await r.json().catch(() => ({}))
    if (!r.ok) { toast.error(d.error || 'Hat nicht geklappt'); return }
    toast.success('E-Mail an deine Eltern ist unterwegs')
  }
  return (
    <div className="mx-auto mt-3 max-w-5xl rounded-lg border border-fp-amber/40 bg-fp-amber/10 px-4 py-3 text-sm text-fp-amber">
      <p>👪 Deine Eltern müssen noch zustimmen. Bis dahin kannst du dich umsehen, aber noch nichts schreiben oder anfragen.</p>
      <div className="mt-2 flex flex-wrap gap-2">
        <input aria-label="E-Mail eines Elternteils" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="E-Mail eines Elternteils"
          className="rounded-lg border border-fp-amber/40 bg-fp-dark-100 px-3 py-1.5 text-fp-silver outline-none" />
        <button type="button" onClick={resend} className="rounded-lg bg-fp-amber px-3 py-1.5 font-medium text-fp-dark">E-Mail (erneut) senden</button>
      </div>
    </div>
  )
}
