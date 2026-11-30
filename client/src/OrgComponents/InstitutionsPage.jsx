import React, { useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import { Building2, Lock, MailCheck, ClipboardCheck, Send, Clock, CheckCircle2, XCircle, Ban } from 'lucide-react'
import ApiUrlContext from '../Api'
import { UserSessionContext } from '../UserComponents/SessionContext'
import { call } from './orgApi'
import { CaseThread } from '../components/CaseTimeline'
import { loginState } from '../utils/links'

// "Für Institutionen" (2026-10-19, Wunsch Gründer): Hochschulen, Schulen, Vereine und Kollektive bekommen ihren
// Bereich nur noch per Bewerbung. CrewKit-Admins prüfen und schalten frei (Admin -> Institutionen,
// server routes/orgs.py AdminOrgApplicationById). Grund: Selbst-Anlegen machte die normale Seite zu komplex und
// überschnitt sich mit Projekt-Gruppen. Muster wie "Für Unternehmen"-Seiten bei Airbnb/Kleinanzeigen.
const KINDS = [['hochschule', 'Hochschule'], ['schule', 'Schule'], ['verein', 'Verein'], ['kollektiv', 'Kollektiv'], ['firma', 'Firma']]
const STATES = ['Baden-Württemberg', 'Bayern', 'Berlin', 'Brandenburg', 'Bremen', 'Hamburg', 'Hessen', 'Mecklenburg-Vorpommern',
  'Niedersachsen', 'Nordrhein-Westfalen', 'Rheinland-Pfalz', 'Saarland', 'Sachsen', 'Sachsen-Anhalt', 'Schleswig-Holstein', 'Thüringen']
const LENDING = [['internal', 'Nur an eigene Mitglieder'], ['public', 'Auch öffentlich an alle'], ['both', 'Beides (je Gerät wählbar)']]
const STATUS = {
  pending: { text: 'In Prüfung', icon: Clock, cls: 'text-fp-amber border-fp-amber/40 bg-fp-amber/10' },
  active: { text: 'Freigeschaltet', icon: CheckCircle2, cls: 'text-green-400 border-green-500/40 bg-green-500/10' },
  rejected: { text: 'Abgelehnt', icon: XCircle, cls: 'text-fp-magenta-50 border-fp-magenta/40 bg-fp-magenta/10' },
  // 2026-10-27: gesperrte (Moderation) erschienen vorher als „In Prüfung“ (unbekannter Status -> Rückfall auf pending)
  suspended: { text: 'Gesperrt', icon: Ban, cls: 'text-fp-magenta-50 border-fp-magenta/40 bg-fp-magenta/10' },
  dissolved: { text: 'Aufgelöst', icon: Ban, cls: 'text-fp-silver/60 border-fp-silver/30 bg-fp-dark-100' },
}
const BENEFITS = [
  [Building2, 'Eigener Bereich', 'Eure Seite mit Rollen: Gründer:in, Admin, Manager:in, Mitglied.'],
  [Lock, 'Intern verleihen', 'Geräte nur für Mitglieder – oder öffentlich für alle.'],
  [MailCheck, 'Beitritt per Uni-Mail', 'Wer eine Adresse eurer Domain hat, tritt ohne Freigabe bei.'],
  [ClipboardCheck, 'Eure Regeln', 'Ausleih-Dauer, Einweisung, Höchstzahl – gelten bei jeder Anfrage.'],
]
const field = 'w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan'
const EMPTY = { name: '', kind: 'hochschule', website: '', email_domain: '', description: '', street: '', postal_code: '', city: '',
  state: '', contact_role: '', contact_email: '', expected_members: '', expected_items: '', lending: 'internal', confirm: false }

function Label({ text, hint, children }) {
  return (
    <label className="block text-sm">
      <span className="text-fp-silver">{text}</span>
      {children}
      {hint && <span className="mt-1 block text-xs text-fp-silver/60">{hint}</span>}
    </label>
  )
}

export default function InstitutionsPage() {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser } = UserSessionContext()
  const [apps, setApps] = useState([])
  const [form, setForm] = useState(EMPTY)
  const [showForm, setShowForm] = useState(false)
  const [sending, setSending] = useState(false)
  const set = (key) => (e) => setForm(f => ({ ...f, [key]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))

  useEffect(() => {
    if (currentUser) call(apiUrl, 'my/org-applications').then(setApps).catch(() => {})
  }, [apiUrl, currentUser])

  const pending = apps.some(a => a.status === 'pending')
  const required = ['name', 'description', 'street', 'postal_code', 'city', 'state', 'contact_role', 'contact_email', 'expected_members', 'expected_items']
  const complete = required.every(k => String(form[k]).trim()) && form.confirm
  // Was fehlt noch? (2026-10-27: vorher blieb der Knopf grau ohne Hinweis)
  const LABELS = { name: 'Name', description: 'Beschreibung', street: 'Straße', postal_code: 'PLZ', city: 'Ort', state: 'Bundesland',
    contact_role: 'Funktion', contact_email: 'E-Mail', expected_members: 'Mitglieder', expected_items: 'Geräte' }
  const missing = [...required.filter(k => !String(form[k]).trim()).map(k => LABELS[k]), ...(form.confirm ? [] : ['Bestätigung'])]

  const submit = async (e) => {
    e.preventDefault()
    setSending(true)
    try {
      const created = await call(apiUrl, 'orgs', 'POST', {
        ...form, expected_members: Number(form.expected_members), expected_items: Number(form.expected_items),
      })
      setApps(a => [created, ...a])
      setForm(EMPTY)
      setShowForm(false)
      toast.success('Bewerbung gesendet – wir melden uns per Glocke.')
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (err) {
      toast.error(err.message)
    } finally {
      setSending(false)
    }
  }

  const openForm = () => {
    setShowForm(true)
    requestAnimationFrame(() => document.getElementById('bewerbung')?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
  }

  return (
    <section className="mx-auto max-w-3xl px-4 py-6 md:py-12 text-fp-silver">
      <p className="text-xs uppercase tracking-wide text-fp-cyan">Für Hochschulen, Schulen, Vereine & Kollektive</p>
      <h1 className="ck-pixelschrift mt-1 text-2xl md:text-4xl font-bold">CrewKit für Institutionen</h1>
      <p className="mt-2 text-sm md:text-base text-fp-silver/70">
        Ein eigener Bereich für euer Equipment: intern an Mitglieder verleihen, mit Rollen, Buchungen und Regeln –
        ohne eigene Website. Jede Institution prüfen wir vorher, damit nur echte Einrichtungen einen Bereich bekommen.
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        {!pending && <button type="button" onClick={openForm} className="rounded-lg bg-fp-amber px-4 py-2.5 text-sm font-semibold text-fp-dark">Als Institution bewerben</button>}
        <Link to="/orgs" className="rounded-lg border border-fp-cyan/30 px-4 py-2.5 text-sm text-fp-cyan">Institutionen ansehen</Link>
      </div>

      {apps.length > 0 && (
        <div className="mt-6 space-y-2">
          <h2 className="ck-pixelschrift text-xs uppercase tracking-wide text-fp-silver/60">Deine Bewerbungen</h2>
          {apps.map(a => {
            const st = STATUS[a.status] || { text: a.status, icon: Clock, cls: 'text-fp-silver/60 border-fp-silver/30' }
            return (
              <div key={a.id} className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-3 text-sm">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium truncate">{a.name}</span>
                  <span className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2 py-0.5 text-xs ${st.cls}`}><st.icon className="w-3.5 h-3.5" /> {st.text}</span>
                </div>
                <p className="mt-0.5 text-xs text-fp-silver/60">{a.kind_text} · {a.city} · gesendet am {new Date(a.created_at).toLocaleDateString('de-DE')}</p>
                {a.status === 'pending' && <p className="mt-1 text-xs text-fp-silver/70">Wir prüfen meist innerhalb weniger Werktage. Du bekommst eine Glocke.</p>}
                {/* Rückfragen der Moderation und deine Antworten (2026-10-20) */}
                {a.status === 'pending' && <CaseThread caseType="org_application" caseId={a.id} title="Rückfragen der Moderation" emptyText="Bisher keine Rückfragen." className="mt-2" />}
                {a.status === 'active' && a.slug && <Link to={`/org/${a.slug}`} className="mt-1 inline-block text-xs text-fp-cyan">Zum Bereich ›</Link>}
                {a.status === 'rejected' && a.review_note && <p className="mt-1 text-xs text-fp-silver/70">Begründung: {a.review_note}</p>}
              </div>
            )
          })}
        </div>
      )}

      <div className="mt-8 grid grid-cols-1 gap-3 sm:grid-cols-2">
        {BENEFITS.map(([Icon, title, text]) => (
          <div key={title} className="flex gap-3 rounded-lg border border-fp-cyan/15 bg-fp-dark-50 p-3">
            <Icon className="mt-0.5 h-5 w-5 shrink-0 text-fp-cyan" />
            <span><span className="block text-sm font-semibold">{title}</span><span className="block text-xs text-fp-silver/60">{text}</span></span>
          </div>
        ))}
      </div>

      <h2 className="ck-pixelschrift mt-8 text-lg font-semibold">So läuft es</h2>
      <ol className="mt-2 space-y-2 text-sm text-fp-silver/80">
        <li><strong className="text-fp-amber">1. Bewerben</strong> – rund 5 Minuten, mit deinem persönlichen Konto. Du wirst Ansprechperson.</li>
        <li><strong className="text-fp-amber">2. Prüfung</strong> – ein CrewKit-Admin prüft die Angaben (Website, Adresse, dienstliche E-Mail).</li>
        <li><strong className="text-fp-amber">3. Freischaltung</strong> – ihr bekommt euren Bereich. Du bist Gründer:in und lädst Mitglieder per Link oder Uni-Mail ein.</li>
      </ol>
      <p className="mt-3 text-xs text-fp-silver/60">Kostenlos bis 50 Mitglieder und 100 Anzeigen. Mehr mit Lizenz (Anfrage später im Bereich).</p>
      <p className="mt-1 text-xs text-fp-silver/60">Nur ein Filmprojekt mit Team? Dafür brauchst du keine Institution – <Link to="/project/new" className="text-fp-cyan underline underline-offset-2">starte ein Projekt</Link>.</p>

      {showForm && !pending && (
        <div id="bewerbung" className="mt-8 scroll-mt-20">
          {!currentUser ? (
            <div className="rounded-lg border border-fp-amber/30 bg-fp-dark-50 p-4 text-sm">
              <p>Melde dich mit deinem persönlichen Konto an. Du wirst die Ansprechperson der Institution.</p>
              <div className="mt-3 flex gap-2">
                <Link to="/login" state={loginState()} className="rounded-lg bg-fp-amber px-4 py-2 font-semibold text-fp-dark">Anmelden</Link>
                <Link to="/signup" className="rounded-lg border border-fp-cyan/30 px-4 py-2 text-fp-cyan">Registrieren</Link>
              </div>
            </div>
          ) : (
            <form onSubmit={submit} className="space-y-6 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4 md:p-6">
              <h2 className="flex items-center gap-2 text-lg font-semibold"><Send className="w-5 h-5 text-fp-amber" /> Bewerbung</h2>

              <fieldset className="space-y-3">
                <legend className="mb-1 text-xs uppercase tracking-wide text-fp-cyan">1 · Institution</legend>
                <Label text="Name *"><input value={form.name} onChange={set('name')} maxLength={80} placeholder="z. B. Filmklub der Uni Köln" className={`mt-1 ${field}`} /></Label>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Label text="Art *"><select value={form.kind} onChange={set('kind')} className={`mt-1 ${field}`}>{KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Label>
                  <Label text="Website" hint="Hilft uns sehr bei der Prüfung."><input value={form.website} onChange={set('website')} maxLength={200} placeholder="https://…" className={`mt-1 ${field}`} /></Label>
                </div>
                <Label text="E-Mail-Domain (freiwillig)" hint="Z. B. uni-koeln.de – später können Mitglieder damit ohne Freigabe beitreten.">
                  <input value={form.email_domain} onChange={set('email_domain')} maxLength={120} placeholder="uni-beispiel.de" className={`mt-1 ${field}`} />
                </Label>
                <Label text="Was wollt ihr verleihen, und wofür? *" hint="Mindestens 30 Zeichen. Z. B. „Kamera- und Tonausrüstung des Medienlabors für Studierende der Filmseminare“.">
                  <textarea value={form.description} onChange={set('description')} maxLength={1500} rows={3} className={`mt-1 ${field}`} />
                </Label>
              </fieldset>

              <fieldset className="space-y-3">
                <legend className="mb-1 text-xs uppercase tracking-wide text-fp-cyan">2 · Adresse (Ausgabe-Ort)</legend>
                <Label text="Straße und Hausnummer *"><input value={form.street} onChange={set('street')} maxLength={120} className={`mt-1 ${field}`} /></Label>
                <div className="grid grid-cols-[7rem_1fr] gap-3">
                  <Label text="PLZ *"><input value={form.postal_code} onChange={set('postal_code')} inputMode="numeric" maxLength={5} className={`mt-1 ${field}`} /></Label>
                  <Label text="Ort *"><input value={form.city} onChange={set('city')} maxLength={80} className={`mt-1 ${field}`} /></Label>
                </div>
                <Label text="Bundesland *"><select value={form.state} onChange={set('state')} className={`mt-1 ${field}`}><option value="">Bitte wählen</option>{STATES.map(s => <option key={s}>{s}</option>)}</select></Label>
              </fieldset>

              <fieldset className="space-y-3">
                <legend className="mb-1 text-xs uppercase tracking-wide text-fp-cyan">3 · Ansprechperson</legend>
                <p className="text-sm text-fp-silver/70">{currentUser.firstName} {currentUser.lastName} (dein Konto)</p>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Label text="Deine Funktion *"><input value={form.contact_role} onChange={set('contact_role')} maxLength={80} placeholder="z. B. Leitung Medienlabor" className={`mt-1 ${field}`} /></Label>
                  <Label text="Dienstliche E-Mail *" hint="Am besten mit der Domain der Institution."><input type="email" autoComplete="email" value={form.contact_email} onChange={set('contact_email')} maxLength={254} className={`mt-1 ${field}`} /></Label>
                </div>
              </fieldset>

              <fieldset className="space-y-3">
                <legend className="mb-1 text-xs uppercase tracking-wide text-fp-cyan">4 · Umfang</legend>
                <div className="grid grid-cols-2 gap-3">
                  <Label text="Mitglieder (ca.) *"><input type="number" min="0" value={form.expected_members} onChange={set('expected_members')} className={`mt-1 ${field}`} /></Label>
                  <Label text="Geräte (ca.) *"><input type="number" min="0" value={form.expected_items} onChange={set('expected_items')} className={`mt-1 ${field}`} /></Label>
                </div>
                <div className="text-sm">
                  <span>Ihr verleiht … *</span>
                  <div className="mt-1 space-y-1">
                    {LENDING.map(([k, l]) => (
                      <label key={k} className="flex min-h-[36px] items-center gap-2"><input type="radio" name="lending" value={k} checked={form.lending === k} onChange={set('lending')} className="accent-fp-cyan" /> {l}</label>
                    ))}
                  </div>
                </div>
              </fieldset>

              <label className="flex items-start gap-2 text-sm">
                <input type="checkbox" checked={form.confirm} onChange={set('confirm')} className="mt-1 accent-fp-amber" />
                <span>Ich darf für diese Institution handeln, und die Angaben stimmen. *</span>
              </label>
              <p className="text-xs text-fp-silver/60">
                Wir nutzen die Angaben nur für Prüfung und Einrichtung; die Kontakt-E-Mail speichern wir verschlüsselt.
                Mehr in der <Link to="/datenschutz" className="text-fp-cyan underline underline-offset-2">Datenschutzerklärung</Link>.
              </p>
              <button type="submit" disabled={!complete || sending} className="w-full rounded-lg bg-fp-amber px-4 py-3 text-sm font-semibold text-fp-dark disabled:opacity-50 sm:w-auto">
                {sending ? 'Wird gesendet…' : 'Bewerbung senden'}
              </button>
              {!complete && <p className="text-xs text-fp-silver/60">Noch offen: {missing.join(', ')}</p>}
            </form>
          )}
        </div>
      )}
    </section>
  )
}
