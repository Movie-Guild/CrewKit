import React, { useCallback, useContext, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router'
import { toast } from 'react-toastify'
import { CheckCircle2, ClipboardList, Copy, Globe, Mail, Trash2 } from 'lucide-react'
import ApiUrlContext from '../Api'
import { UserSessionContext } from '../UserComponents/SessionContext'
import { useConfirm } from '../components/ConfirmDialog'
import { call } from './orgApi'
import { loginState } from '../utils/links'

// Ausleih-Regeln und Beitritt per E-Mail-Domain (2026-10-07, server/core/org_rules.py + org_domains.py).
const field = 'rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan'
const card = 'rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-5'
const smallBtn = 'rounded-lg border px-2.5 py-1 text-xs'
const ROLE_TEXT = { owner: 'Gründer:in', admin: 'Admins', manager: 'Manager:innen', member: 'Mitglieder' }
const STATUS = {
  pending: ['wartet auf Bestätigung', 'text-fp-amber border-fp-amber/40'],
  active: ['aktiv', 'text-green-400 border-green-500/40'],
  paused: ['pausiert', 'text-fp-magenta-50 border-fp-magenta/40'],
}

const copy = (text, what) => { navigator.clipboard?.writeText(text); toast.success(`${what} kopiert`) }

// Kurze Regel-Liste (Anzeige, Bereich der Institution)
export function OrgRulesBox({ rules, title = 'Ausleih-Regeln', className = '' }) {
  if (!rules || rules.length === 0) return null
  return (
    <div className={`rounded-lg border border-fp-amber/30 bg-fp-amber/5 p-4 text-sm ${className}`}>
      <p className="flex items-center gap-2 font-semibold text-fp-amber"><ClipboardList className="w-4 h-4" /> {title}</p>
      <ul className="mt-2 list-disc space-y-0.5 pl-5 text-fp-silver/80">{rules.map(r => <li key={r}>{r}</li>)}</ul>
    </div>
  )
}

const NUMBER_FIELDS = [
  ['max_days', 'Höchstens Tage am Stück', 1, 365],
  ['max_active', 'Offene Ausleihen pro Person', 1, 50],
  ['lead_min_days', 'Mindestens Tage im Voraus', 0, 60],
  ['lead_max_days', 'Höchstens Tage im Voraus', 1, 365],
  ['deposit_eur', 'Kaution in € (vor Ort, 0 = keine)', 0, 5000],
]

// Einstellungen: Standard übernehmen, eigene Regeln oder keine
export function OrgRulesCard({ org, save }) {
  const [mode, setMode] = useState(org.rules_mode || 'none')
  const [draft, setDraft] = useState(org.rules || org.rules_standard || {})
  // Nur bei echten Regel-Änderungen neu setzen (2026-10-27): vorher hing das am ganzen org-Objekt -- jedes Speichern einer
  // anderen Karte (Privatsphäre, Buchungen) verwarf den ungespeicherten Entwurf und schloss „Eigene Regeln“.
  const rulesKey = JSON.stringify(org.rules || org.rules_standard || {})
  useEffect(() => { setMode(org.rules_mode || 'none'); setDraft(JSON.parse(rulesKey)) }, [org.rules_mode, rulesKey])
  const set = (key, value) => setDraft(d => ({ ...d, [key]: value }))
  const choose = (next) => {
    setMode(next)
    if (next !== 'custom') save({ rules_mode: next }, next === 'standard' ? 'Standard-Regeln gelten' : 'Keine Regeln')
  }
  const toggleRole = (role) => set('booking_roles', (draft.booking_roles || []).includes(role)
    ? draft.booking_roles.filter(r => r !== role) : [...(draft.booking_roles || []), role])
  return (
    <div className={`${card} md:col-span-2`}>
      <h2 className="ck-pixelschrift font-semibold">Ausleih-Regeln</h2>
      <p className="mt-1 text-xs text-fp-silver/60">Gelten für alle Anfragen auf Equipment der Institution. Manager:innen und Admins sind ausgenommen.</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {[['standard', 'Standard übernehmen'], ['custom', 'Eigene Regeln'], ['none', 'Keine Regeln']].map(([key, label]) => (
          <button key={key} type="button" onClick={() => choose(key)} className={`${smallBtn} ${mode === key ? 'border-fp-cyan bg-fp-cyan/10 text-fp-cyan' : 'border-fp-silver/30 text-fp-silver/70'}`}>{label}</button>
        ))}
      </div>
      {mode === 'standard' && org.rules_standard && (
        <p className="mt-3 text-xs text-fp-silver/60">Standard: höchstens {org.rules_standard.max_days} Tage am Stück, {org.rules_standard.max_active} offene Ausleihen pro Person, {org.rules_standard.lead_min_days}–{org.rules_standard.lead_max_days} Tage im Voraus. Ändert CrewKit die Vorlage, gilt die neue Fassung.</p>
      )}
      {mode === 'custom' && (
        <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
          {NUMBER_FIELDS.map(([key, label, min, max]) => (
            <label key={key} className="text-sm">{label}
              <input type="number" min={min} max={max} value={draft[key] ?? ''} onChange={(e) => set(key, e.target.value === '' ? '' : Number(e.target.value))} className={`mt-1 block w-full ${field}`} />
            </label>
          ))}
          <label className="text-sm">Abholzeiten / Ort
            <input value={draft.pickup_times || ''} maxLength={300} onChange={(e) => set('pickup_times', e.target.value)} placeholder="z. B. Mo–Fr 10–16 Uhr, Raum A 0.12" className={`mt-1 block w-full ${field}`} />
          </label>
          <div className="text-sm sm:col-span-2">Ausleihen dürfen
            <div className="mt-1 flex flex-wrap gap-3">
              {['member', 'manager', 'admin', 'owner'].map(role => (
                <label key={role} className="inline-flex items-center gap-1.5"><input type="checkbox" checked={(draft.booking_roles || []).includes(role)} onChange={() => toggleRole(role)} /> {ROLE_TEXT[role]}</label>
              ))}
            </div>
          </div>
          <label className="inline-flex items-start gap-2 text-sm sm:col-span-2">
            <input type="checkbox" className="mt-1" checked={!!draft.briefing_required} onChange={(e) => set('briefing_required', e.target.checked)} />
            <span>Pflicht-Einweisung vor der ersten Ausleihe<span className="block text-xs text-fp-silver/60">Manager:innen tragen die Einweisung bei den Mitgliedern ein.</span></span>
          </label>
          {draft.briefing_required && (
            <label className="text-sm sm:col-span-2">Wie bekommt man die Einweisung?
              <input value={draft.briefing_text || ''} maxLength={500} onChange={(e) => set('briefing_text', e.target.value)} placeholder="z. B. jeden Dienstag 14 Uhr im Medienzentrum" className={`mt-1 block w-full ${field}`} />
            </label>
          )}
          <label className="text-sm sm:col-span-2">Weitere Hinweise
            <textarea value={draft.notes || ''} maxLength={1000} rows={2} onChange={(e) => set('notes', e.target.value)} className={`mt-1 block w-full ${field}`} />
          </label>
          <div className="sm:col-span-2">
            <button type="button" onClick={() => save({ rules_mode: 'custom', rules: draft }, 'Regeln gespeichert')} className="rounded-lg bg-fp-amber px-4 py-2 text-sm font-medium text-fp-dark">Regeln speichern</button>
          </div>
        </div>
      )}
    </div>
  )
}

// Einstellungen: Domains der Institution (DNS oder Mail an admin@/webmaster@)
export function OrgDomainsCard({ slug }) {
  const apiUrl = useContext(ApiUrlContext)
  const [dialog, ask] = useConfirm()
  const [domains, setDomains] = useState([])
  const [newDomain, setNewDomain] = useState('')
  const [subs, setSubs] = useState(false)
  const [mailTo, setMailTo] = useState({})
  const [open, setOpen] = useState({})
  const load = useCallback(() => { call(apiUrl, `orgs/${slug}/domains`).then(setDomains).catch(() => {}) }, [apiUrl, slug])
  useEffect(() => { load() }, [load])
  const run = async (fn, ok) => { try { await fn(); if (ok) toast.success(ok); load() } catch (err) { toast.error(err.message) } }
  const add = () => run(async () => { await call(apiUrl, `orgs/${slug}/domains`, 'POST', { domain: newDomain, include_subdomains: subs }); setNewDomain('') }, 'Domain eingetragen – jetzt bestätigen')
  const act = (d, body, ok) => run(() => call(apiUrl, `orgs/${slug}/domains/${d.id}`, 'PATCH', body), ok)
  const remove = async (d) => {
    if (!await ask({ title: `Domain ${d.domain} entfernen?`, text: 'Neue Mitglieder können dann nicht mehr per E-Mail beitreten. Wer über diese Domain Mitglied ist, bleibt normales Mitglied – entferne Personen bei Bedarf einzeln.' })) return
    run(() => call(apiUrl, `orgs/${slug}/domains/${d.id}`, 'DELETE'), 'Domain entfernt')
  }
  return (
    <div className={`${card} md:col-span-2`}>
      {dialog}
      <p className="flex items-center gap-2 font-semibold"><Globe className="w-4 h-4" /> Beitritt per E-Mail-Domain</p>
      <p className="mt-1 text-xs text-fp-silver/60">Wer eine bestätigte Adresse eurer Domain hat (z. B. name@uni-beispiel.de), wird ohne Freigabe Mitglied. Einmal im Jahr bestätigen Mitglieder ihre Adresse neu. Freemail (gmail, web.de …) geht nicht.</p>
      <ul className="mt-3 space-y-3">
        {domains.map(d => {
          const [label, color] = STATUS[d.status] || STATUS.pending
          return (
            <li key={d.id} className="rounded-lg border border-fp-cyan/15 p-3 text-sm">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium">@{d.domain}{d.include_subdomains ? ' (+ Subdomains)' : ''} <span className={`ml-1 rounded-full border px-2 py-0.5 text-xs ${color}`}>{label}</span></span>
                <span className="flex flex-wrap gap-2">
                  <label className="inline-flex items-center gap-1 text-xs text-fp-silver/70"><input type="checkbox" checked={d.include_subdomains} onChange={(e) => act(d, { action: 'subdomains', include_subdomains: e.target.checked })} /> Subdomains</label>
                  <button aria-label={`Domain ${d.domain} entfernen`} type="button" onClick={() => remove(d)} className={`${smallBtn} border-fp-silver/30 text-fp-silver/60`}><Trash2 className="inline w-3.5 h-3.5" /></button>
                </span>
              </div>
              {d.status === 'active' && <p className="mt-1 text-xs text-fp-silver/60">Bestätigt per {d.method === 'dns' ? 'DNS (monatliche Prüfung)' : `Mail (gültig bis ${new Date(d.expires_at).toLocaleDateString('de-DE')})`}.</p>}
              {d.status === 'active' && d.method === 'mail' && (
                <button type="button" onClick={() => setOpen(o => ({ ...o, [d.id]: !o[d.id] }))} className={`${smallBtn} mt-2 border-fp-cyan/40 text-fp-cyan`}>{open[d.id] ? 'Schließen' : 'Erneuern oder auf DNS umstellen'}</button>
              )}
              {(d.status !== 'active' || (d.method === 'mail' && open[d.id])) && (
                <div className="mt-2 grid grid-cols-1 gap-3 md:grid-cols-2">
                  <div className="rounded-lg bg-fp-dark-100 p-3 text-xs">
                    <p className="font-semibold text-fp-silver">Weg 1: DNS-Eintrag (für eure IT)</p>
                    <p className="mt-1 text-fp-silver/60">TXT-Eintrag anlegen:</p>
                    <p className="mt-1 break-all">Name: <code>{d.txt_name}</code> <button aria-label="Name kopieren" type="button" onClick={() => copy(d.txt_name, 'Name')} className="text-fp-cyan"><Copy className="inline w-3 h-3" /></button></p>
                    <p className="break-all">Wert: <code>{d.txt_value}</code> <button aria-label="Wert kopieren" type="button" onClick={() => copy(d.txt_value, 'Wert')} className="text-fp-cyan"><Copy className="inline w-3 h-3" /></button></p>
                    <button type="button" onClick={() => act(d, { action: 'check_dns' }, 'Domain bestätigt')} className={`${smallBtn} mt-2 border-fp-cyan/40 text-fp-cyan`}>Eintrag prüfen</button>
                  </div>
                  <div className="rounded-lg bg-fp-dark-100 p-3 text-xs">
                    <p className="font-semibold text-fp-silver">Weg 2: Mail an eine Admin-Adresse</p>
                    <p className="mt-1 text-fp-silver/60">Wer dieses Postfach liest, bestätigt per Klick (wie bei SSL-Zertifikaten).</p>
                    <select aria-label="Admin-Adresse für die Bestätigung" value={mailTo[d.id] || d.mail_options[0]} onChange={(e) => setMailTo(m => ({ ...m, [d.id]: e.target.value }))} className={`${field} mt-2 w-full py-1 text-xs`}>
                      {d.mail_options.map(a => <option key={a} value={a}>{a}</option>)}
                    </select>
                    <button type="button" onClick={() => act(d, { action: 'send_mail', address: mailTo[d.id] || d.mail_options[0] }, 'Mail gesendet')} className={`${smallBtn} mt-2 border-fp-cyan/40 text-fp-cyan`}><Mail className="inline w-3.5 h-3.5" /> Mail senden</button>
                  </div>
                </div>
              )}
            </li>
          )
        })}
      </ul>
      <label htmlFor="org-new-domain" className="mt-3 block text-xs text-fp-silver/70">Neue E-Mail-Domain</label>
      <div className="mt-1 flex flex-wrap items-center gap-2">
        <input id="org-new-domain" value={newDomain} onChange={(e) => setNewDomain(e.target.value)} placeholder="uni-beispiel.de" className={`${field} flex-1`} />
        <label className="inline-flex items-center gap-1 text-xs text-fp-silver/70"><input type="checkbox" checked={subs} onChange={(e) => setSubs(e.target.checked)} /> auch Subdomains (z. B. stud.…)</label>
        <button type="button" onClick={add} disabled={newDomain.trim().length < 4} className="rounded-lg bg-fp-amber px-3 py-2 text-sm font-medium text-fp-dark disabled:opacity-50">Domain eintragen</button>
      </div>
    </div>
  )
}

// Seite der Institution: mit eigener Adresse beitreten
export function DomainJoinBox({ slug, domains, renew = false }) {
  const apiUrl = useContext(ApiUrlContext)
  const [email, setEmail] = useState('')
  const [sent, setSent] = useState('')
  if (!domains || domains.length === 0) return null
  const send = async () => {
    try { await call(apiUrl, `orgs/${slug}/domain-join`, 'POST', { email }); setSent(email); setEmail('') } catch (err) { toast.error(err.message) }
  }
  return (
    <div className={`${card} mt-4`}>
      <p className="font-semibold">{renew ? 'Mitgliedschaft neu bestätigen: ' : 'Mit deiner Adresse '}{domains.filter(d => !d.startsWith('*.')).map(d => `@${d}`).join(' oder ')}{renew ? '' : ' beitreten'}</p>
      {renew && <p className="mt-1 text-xs text-fp-amber">Einmal im Jahr bestätigst du, dass die Adresse noch zu dir gehört. Sonst endet die Mitgliedschaft.</p>}
      {sent
        ? <p className="mt-2 text-sm text-green-400">Link gesendet an {sent}. Öffne die E-Mail und tippe auf „Bestätigen“.</p>
        : <div className="mt-2 flex flex-wrap gap-2">
            <input aria-label="Deine E-Mail-Adresse bei der Institution" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder={`name@${domains[0].replace('*.', '')}`} className={`${field} flex-1`} />
            <button type="button" onClick={send} disabled={!email.includes('@')} className="rounded-lg bg-fp-amber px-4 py-2 text-sm font-medium text-fp-dark disabled:opacity-50">Link senden</button>
          </div>}
      <p className="mt-2 text-xs text-fp-silver/60">Die Institution sieht nur die Domain, nicht deine Adresse. Einmal im Jahr bestätigst du sie neu.</p>
    </div>
  )
}

// Übersicht: Institution über die eigene Adresse finden
export function DomainLookupBox() {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser } = UserSessionContext()
  const [email, setEmail] = useState('')
  const [found, setFound] = useState(null)
  const [sent, setSent] = useState('')
  if (!currentUser) return null
  const search = async () => { try { setFound(await call(apiUrl, 'org-domains/lookup', 'POST', { email })); setSent('') } catch (err) { toast.error(err.message) } }
  const join = async (org) => { try { await call(apiUrl, `orgs/${org.slug}/domain-join`, 'POST', { email }); setSent(org.name) } catch (err) { toast.error(err.message) } }
  return (
    <div className={`${card} mt-6`}>
      <p className="font-semibold">Mit Hochschul- oder Vereins-Adresse beitreten</p>
      <label htmlFor="org-join-email" className="mt-2 block text-xs text-fp-silver/70">Deine E-Mail-Adresse bei der Hochschule oder dem Verein</label>
      <div className="mt-1 flex flex-wrap gap-2">
        <input id="org-join-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="name@uni-beispiel.de" className={`${field} flex-1`} />
        <button type="button" onClick={search} disabled={!email.includes('@')} className="rounded-lg border border-fp-cyan/40 px-4 py-2 text-sm text-fp-cyan disabled:opacity-50">Suchen</button>
      </div>
      {sent && <p className="mt-2 text-sm text-green-400">Link für {sent} gesendet an {email}. Öffne die E-Mail und tippe auf „Bestätigen“.</p>}
      {!sent && found && (found.length === 0
        ? <p className="mt-2 text-sm text-fp-silver/60">Keine Institution mit dieser Domain. Frag deine Institution nach einem Einladungs-Link.</p>
        : <ul className="mt-2 space-y-1">{found.map(o => (
            <li key={o.id} className="flex items-center justify-between gap-2 text-sm"><span>{o.name} <span className="text-xs text-fp-silver/60">· {o.kind_text}</span></span>
              <button type="button" onClick={() => join(o)} className="rounded-lg bg-fp-amber px-3 py-1.5 text-xs font-medium text-fp-dark">Link senden</button></li>
          ))}</ul>)}
    </div>
  )
}

function ConfirmShell({ title, children }) {
  return (
    <section className="mx-auto max-w-lg px-4 py-16 text-fp-silver">
      <div className={card}>
        <h1 className="text-xl font-semibold">{title}</h1>
        {children}
      </div>
    </section>
  )
}

// Link aus der Mail an name@domain (eingeloggt, Knopf statt automatischem Klick)
export function OrgJoinConfirmPage() {
  const { token } = useParams()
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser } = UserSessionContext()
  const [done, setDone] = useState(null)
  const confirm = async () => { try { setDone(await call(apiUrl, 'org-domains/join-confirm', 'POST', { token })) } catch (err) { toast.error(err.message) } }
  return (
    <ConfirmShell title="Mitgliedschaft bestätigen">
      {done ? (
        <p className="mt-3 flex items-center gap-2 text-green-400"><CheckCircle2 className="w-5 h-5" /> {done.renewed ? `Bestätigt – du bleibst Mitglied bei ${done.org}.` : `Willkommen bei ${done.org}!`} <Link to={`/org/${done.slug}`} className="underline">Zur Institution</Link></p>
      ) : currentUser ? (
        <>
          <p className="mt-2 text-sm text-fp-silver/70">Tippe auf „Bestätigen“, um deine Adresse für die Institution zu bestätigen.</p>
          <button type="button" onClick={confirm} className="mt-4 rounded-lg bg-fp-amber px-4 py-2 text-sm font-medium text-fp-dark">Bestätigen</button>
        </>
      ) : (
        <p className="mt-2 text-sm text-fp-silver/70">Bitte <Link to="/login" state={loginState()} className="text-fp-cyan underline">melde dich an</Link> – mit dem Konto, mit dem du den Beitritt angefragt hast. Öffne danach den Link aus der E-Mail noch einmal.</p>
      )}
    </ConfirmShell>
  )
}

// Link aus der Mail an admin@/webmaster@ der Domain (ohne Login)
export function OrgDomainConfirmPage() {
  const { token } = useParams()
  const apiUrl = useContext(ApiUrlContext)
  const [done, setDone] = useState(null)
  const confirm = async () => { try { setDone(await call(apiUrl, 'org-domains/confirm', 'POST', { token })) } catch (err) { toast.error(err.message) } }
  return (
    <ConfirmShell title="Domain für CrewKit bestätigen">
      {done ? (
        <p className="mt-3 flex items-center gap-2 text-green-400"><CheckCircle2 className="w-5 h-5" /> Danke! @{done.domain} gehört jetzt zu {done.org}.</p>
      ) : (
        <>
          <p className="mt-2 text-sm text-fp-silver/70">Eine Institution möchte eure Domain auf CrewKit nutzen: Wer eine bestätigte Adresse dieser Domain hat, kann ohne Freigabe Mitglied werden. Bestätige nur, wenn das so gewollt ist.</p>
          <button type="button" onClick={confirm} className="mt-4 rounded-lg bg-fp-amber px-4 py-2 text-sm font-medium text-fp-dark">Bestätigen</button>
        </>
      )}
    </ConfirmShell>
  )
}
