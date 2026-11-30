import React, { useContext, useState } from 'react'
import { useSearchParams } from 'react-router'
import { CheckCircle2, Scale } from 'lucide-react'
import ApiUrlContext from '../Api'
import { UserSessionContext } from '../UserComponents/SessionContext'
import { apiRequest, errorText } from '../utils/apiRequest'

// Kontakt + Widerspruch (2026-10-20). Vorher ein EquipMe-Rest: nur eine Mail, englische Meldungen, nichts im Admin-Bereich.
// Jetzt landet jede Nachricht im Admin-Reiter „Feedback“ (Glocke an die Admins) und zusätzlich per Mail.
// ?bezug=report:12 (aus den Mitteilungen der Moderation, Knopf „Widersprechen“) = Widerspruch mit Bezug zur Maßnahme.
const REFERENCE_TEXT = {
  report: 'eine Entscheidung zu einer Meldung', project: 'dein verborgenes Projekt', review: 'eine entfernte Bewertung',
  place_review: 'einen entfernten Ortsbericht', equipment: 'eine Anzeige', user: 'eine Maßnahme an deinem Konto',
  owner: 'eine Maßnahme an deinem Konto', org: 'die Sperre deiner Institution',
}
const field = 'w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-4 py-2.5 text-base text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan transition'

function ContactUsPage() {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser, role } = UserSessionContext()
  const [params] = useSearchParams()
  const bezug = params.get('bezug') || ''
  const refKind = bezug.split(':')[0]
  const isAppeal = !!REFERENCE_TEXT[refKind]
  const loggedIn = !!currentUser && (role === 'user' || role === 'owner')
  const [form, setForm] = useState({ name: '', email: '', subject: isAppeal ? 'Widerspruch' : '', message: '' })
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const [sent, setSent] = useState(false)

  const change = (e) => setForm({ ...form, [e.target.name]: e.target.value })
  const submit = async (e) => {
    e.preventDefault()
    setSending(true); setError('')
    const { ok, data } = await apiRequest(apiUrl, 'contact/form', 'POST', { ...form, reference: isAppeal ? bezug : undefined })
    setSending(false)
    if (!ok) return setError(errorText(data, 'Senden hat nicht geklappt. Bitte später noch einmal versuchen.'))
    setSent(true)
    window.scrollTo({ top: 0, behavior: 'smooth' })   // Bestätigung steht oben; am Handy war man noch beim Knopf unten
  }

  return (
    <div className="min-h-screen bg-fp-dark py-12">
      <div className="container mx-auto max-w-md px-4">
        <div className="mb-8 text-center">
          <h1 className="mb-2 text-3xl font-semibold text-fp-silver">{isAppeal ? 'Widerspruch' : 'Kontakt'}</h1>
          <p className="text-fp-silver/60">{isAppeal ? 'Du hältst eine Entscheidung der Moderation für falsch? Schreib uns, warum.' : 'Wir helfen dir gerne weiter.'}</p>
        </div>

        {sent ? (
          <div className="rounded-xl border border-green-500/30 bg-fp-dark-50 p-6 text-center">
            <CheckCircle2 className="mx-auto mb-3 h-10 w-10 text-green-400" />
            <p className="font-semibold text-fp-silver">Danke! Deine Nachricht ist angekommen.</p>
            <p className="mt-2 text-sm text-fp-silver/70">
              {loggedIn ? 'Wir antworten dir als Nachricht hier auf CrewKit.' : 'Wir antworten dir an die angegebene E-Mail-Adresse.'}
              {isAppeal && ' Wir prüfen die Entscheidung noch einmal.'}
            </p>
          </div>
        ) : (
          <form onSubmit={submit} className="space-y-4 rounded-xl border border-fp-cyan/20 bg-fp-dark-50 p-6">
            {isAppeal && (
              <p className="flex gap-2 rounded-lg border border-fp-amber/30 bg-fp-amber/10 p-3 text-sm text-fp-silver/90">
                <Scale className="mt-0.5 h-4 w-4 shrink-0 text-fp-amber" />
                <span>Dein Widerspruch betrifft {REFERENCE_TEXT[refKind]}. Die Moderation sieht, worum es geht – du musst keine Nummer angeben.</span>
              </p>
            )}
            {loggedIn ? (
              <p className="text-sm text-fp-silver/70">Du schreibst als <span className="text-fp-silver">{currentUser.firstName} {currentUser.lastName}</span>.</p>
            ) : (
              <>
                <div>
                  <label htmlFor="name" className="mb-1 block text-sm text-fp-silver">Name</label>
                  <input type="text" id="name" name="name" value={form.name} onChange={change} maxLength={100} autoComplete="name" className={field} />
                </div>
                <div>
                  <label htmlFor="email" className="mb-1 block text-sm text-fp-silver">E-Mail (für die Antwort)</label>
                  <input type="email" id="email" name="email" value={form.email} onChange={change} maxLength={254} autoComplete="email" className={field} required />
                </div>
              </>
            )}
            <div>
              <label htmlFor="subject" className="mb-1 block text-sm text-fp-silver">Betreff</label>
              <input type="text" id="subject" name="subject" value={form.subject} onChange={change} maxLength={200} className={field} required />
            </div>
            <div>
              <label htmlFor="message" className="mb-1 block text-sm text-fp-silver">{isAppeal ? 'Warum ist die Entscheidung falsch?' : 'Nachricht'}</label>
              <textarea id="message" name="message" value={form.message} onChange={change} maxLength={5000} rows="5" className={field} required />
            </div>
            {error && <p role="alert" className="text-sm text-fp-magenta-50">{error}</p>}
            <button type="submit" disabled={sending}
              className="w-full rounded-lg bg-fp-amber py-2.5 font-semibold text-fp-dark transition hover:bg-fp-magenta-200 hover:text-white disabled:opacity-60">
              {sending ? 'Wird gesendet …' : isAppeal ? 'Widerspruch senden' : 'Nachricht senden'}
            </button>
          </form>
        )}
      </div>
    </div>
  )
}

export default ContactUsPage
