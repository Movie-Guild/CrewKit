import React, { useCallback, useContext, useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { toast } from 'react-toastify'
import { Building2, Copy, Plus, Users, Package, CalendarCheck, Settings } from 'lucide-react'
import ApiUrlContext from '../Api'
import { UserSessionContext } from '../UserComponents/SessionContext'
import { profilePath, loginState } from '../utils/links'
import { call } from './orgApi'
import { CaseThread } from '../components/CaseTimeline'
import { DomainJoinBox, DomainLookupBox, OrgDomainsCard, OrgRulesBox, OrgRulesCard } from './OrgDomainsRules'
import { imgProps, SIZES } from '../utils/images'
import { OrgAppearanceCard, OrgFacts, OrgHero, OrgListCard, OrgVisibilityCard } from './OrgLook'

// Institutionen: Hochschulen, Schulen, Vereine, Kollektive (2026-10-06, server/core/orgs.py).
// Eigener Bereich mit Rollen (Gründer:in, Admin, Manager:in, Mitglied), internem Equipment,
// Buchungen und Lizenz-Stufe -- "wie Microsoft Teams", damit keine eigene Website nötig ist.
const ROLE_TEXT = { owner: 'Gründer:in', admin: 'Admin', manager: 'Manager:in', member: 'Mitglied' }
const STATUS_TEXT = { requested: 'möchte beitreten', domain_pending: 'E-Mail-Bestätigung offen', invited: 'eingeladen', blocked: 'gesperrt' }
// Was jede Rolle darf (2026-10-27, Gründer: „wie schaltet man Admins mit mehr und weniger Rechten frei?“) -- server routes/orgs.py
const ROLE_HELP = [
  ['owner', 'alles; als Einzige:r Admins ernennen/entfernen, Rolle weitergeben, Institution auflösen'],
  ['admin', 'Mitglieder aufnehmen, sperren, zu Manager:in machen; Einstellungen, Einladungs-Link, Lizenz'],
  ['manager', 'Equipment einstellen und bearbeiten, Buchungen annehmen, Übergabe/Rückgabe, Einweisungen'],
  ['member', 'Equipment sehen und ausleihen'],
]

// Institution auflösen (2026-10-27): nur Gründer:in, Name eintippen; Server prüft offene Ausleihen
function DissolveCard({ org, slug }) {
  const apiUrl = useContext(ApiUrlContext)
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [busy, setBusy] = useState(false)
  const ok = name.trim().toLowerCase() === org.name.toLowerCase()
  const dissolve = async (e) => {
    e.preventDefault()
    if (!ok || busy) return
    setBusy(true)
    try {
      const r = await call(apiUrl, `orgs/${slug}/dissolve`, 'POST', { confirm: name })
      toast.success(`${org.name} ist aufgelöst${r.archived ? ` – ${r.archived} Anzeige(n) mit Ausleih-Verlauf archiviert` : ''}.`)
      navigate('/dashboard', { state: { view: 'Institutionen' } })
    } catch (err) { toast.error(err.message); setBusy(false) }
  }
  return (
    <form onSubmit={dissolve} className={`${card} border-fp-magenta/40 md:col-span-2`}>
      <h2 className="ck-pixelschrift font-semibold text-fp-magenta-50">Institution auflösen</h2>
      <p className="mt-1 text-xs text-fp-silver/70">Unwiderruflich: Alle Mitglieder werden entfernt (sie bekommen eine Nachricht), alle Anzeigen
        verschwinden – Anzeigen mit früheren Ausleihen bleiben nur im Verlauf. Geht erst, wenn keine Ausleihe mehr offen ist.
        Willst du nur gehen? Gib vorher die Rolle „Gründer:in“ unter „Mitglieder“ weiter.</p>
      <label className="mt-3 block text-sm">Zur Bestätigung den Namen eintippen: <span className="font-medium">{org.name}</span>
        <input value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" className={`mt-1 block w-full ${field}`} />
      </label>
      <button type="submit" disabled={!ok || busy} className="mt-3 rounded-lg border border-fp-magenta/60 px-3 py-2 text-sm font-medium text-fp-magenta-50 disabled:opacity-40">
        {busy ? 'Wird aufgelöst …' : 'Endgültig auflösen'}
      </button>
    </form>
  )
}
const field = 'rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan'
const card = 'rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-5'

// Lizenz als Fall (2026-10-20): Anfrage mit kurzer Begründung, Stand (offen/abgelehnt/freigeschaltet), Rückfragen der
// Moderation und Antworten im Verlauf. Vorher: nur ein Knopf, Rückfragen waren nicht möglich.
function LicenseCard({ org, slug, card, onChanged }) {
  const apiUrl = useContext(ApiUrlContext)
  const [note, setNote] = useState('')
  const open = org.plan !== 'pro' && org.plan_requested_at && !org.plan_review_status
  useEffect(() => {   // Glocke "?tab=einstellungen#lizenz": zur Karte springen, sobald sie da ist
    if (window.location.hash !== '#lizenz') return undefined
    // Karten darüber (Domains, Regeln) laden nach und verschieben die Seite -- kurz warten
    const t = setTimeout(() => document.getElementById('lizenz')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 700)
    return () => clearTimeout(t)
  }, [])
  const request = async (e) => {
    e.preventDefault()
    try { await call(apiUrl, `orgs/${slug}/license`, 'POST', { note }); toast.success('Lizenz angefragt'); setNote(''); onChanged() } catch (err) { toast.error(err.message) }
  }
  return (
    <div id="lizenz" className={card}>
      <h2 className="ck-pixelschrift font-semibold">Lizenz</h2>
      <p className="mt-1 text-sm text-fp-silver/70">{org.plan === 'pro' ? 'Freigeschaltet – keine Grenzen.'
        : `Kostenlos: ${org.members}/${org.limits?.members} Mitglieder und ${org.items}/${org.limits?.items} Anzeigen.`}</p>
      {open && <p className="mt-2 text-xs text-fp-amber">Angefragt am {new Date(org.plan_requested_at).toLocaleDateString('de-DE')} – wir melden uns.{org.plan_request_note ? ` Eure Begründung: „${org.plan_request_note}“` : ''}</p>}
      {org.plan !== 'pro' && org.plan_review_status === 'rejected' && <p className="mt-2 text-xs text-fp-magenta-50">Letzte Anfrage abgelehnt: {org.plan_review_note}</p>}
      {org.plan !== 'pro' && !open && (
        <form onSubmit={request} className="mt-2 space-y-2">
          <label className="block text-xs text-fp-silver/70">Wofür braucht ihr mehr?
          <textarea value={note} onChange={(e) => setNote(e.target.value)} rows={2} minLength={10} maxLength={600} required
            placeholder="z. B. „140 Studierende ab Oktober, 120 Geräte im Medienlabor“"
            className="mt-1 w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan" />
          </label>
          <button type="submit" className="rounded-lg bg-fp-amber px-3 py-2 text-sm font-medium text-fp-dark">Lizenz anfragen</button>
        </form>
      )}
      {(org.plan_requested_at || org.plan === 'pro') && <CaseThread caseType="org_license" caseId={org.id} title="Verlauf mit CrewKit" headingLevel={3} emptyText="Bisher keine Nachrichten." className="mt-3" />}
    </div>
  )
}

// Privatsphäre der Institution (2026-10-21, server core/orgs.py LOCATION_MODES). Vorher nur ein Schalter „Genauen Pin
// zeigen“, der ab Freischaltung an war – Nutzerfund: „seltsam, dass man sofort den genauen Pin sieht“.
const LOCATION_OPTIONS = [
  ['area', 'Ungefährer Bereich', 'Alle sehen nur PLZ, Ort und einen Kreis. Die Adresse steht in der Ausleihe, sobald ihr zusagt.'],
  ['members', 'Genauer Pin nur für Mitglieder', 'Mitglieder sehen Adresse und Pin, alle anderen nur den Bereich.'],
  ['public', 'Genauer Pin für alle', 'Für Hochschulen, Schulen und Vereine mit öffentlicher Adresse.'],
]
function PrivacyCard({ org, save }) {
  const p = org.privacy || {}
  return (
    <div className={`${card} md:col-span-2`}>
      <h2 className="ck-pixelschrift font-semibold">Privatsphäre</h2>
      <fieldset className="mt-3 min-w-0">
        <legend className="text-sm text-fp-silver/80">Standort eurer Anzeigen</legend>
        <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-3">
          {LOCATION_OPTIONS.map(([value, label, hint]) => (
            <label key={value} className={`flex cursor-pointer items-start gap-2 rounded-lg border p-3 text-sm ${p.location === value ? 'border-fp-cyan bg-fp-cyan/5' : 'border-fp-cyan/20'}`}>
              <input type="radio" name="org-location" checked={p.location === value} onChange={() => save({ location_visibility: value })} className="mt-1 shrink-0" />
              <span>{label}<span className="block text-xs text-fp-silver/60">{hint}</span></span>
            </label>
          ))}
        </div>
      </fieldset>
      {/* Liste + Suchmaschinen: OrgVisibilityCard (OrgLook.jsx, 2026-10-29) */}
      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" checked={p.show_member_count !== false} onChange={(e) => save({ show_member_count: e.target.checked })} className="mt-1 shrink-0" />
          <span>Mitgliederzahl öffentlich zeigen
            <span className="block text-xs text-fp-silver/60">Aus: Nur Mitglieder sehen, wie viele ihr seid.</span></span>
        </label>
        <label className="block text-sm sm:col-span-2">Wer sieht die Mitgliederliste?
          <select value={p.member_list || 'members'} onChange={(e) => save({ member_list: e.target.value })} className={`mt-1 block w-full ${field}`}>
            <option value="members">Alle Mitglieder</option>
            <option value="staff">Nur Admins und Manager:innen (z. B. Schulen mit Minderjährigen)</option>
          </select>
          <span className="mt-1 block text-xs text-fp-silver/60">Bei „Nur Admins“ sehen Mitglieder nur die Ansprechpersonen und sich selbst.</span>
        </label>
      </div>
    </div>
  )
}

export function OrganizationsPage({ embedded = false }) {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser } = UserSessionContext()
  const [all, setAll] = useState([])
  const [mine, setMine] = useState([])
  useEffect(() => {
    call(apiUrl, 'orgs').then(setAll).catch(() => {})
    if (currentUser) call(apiUrl, 'my/orgs').then(setMine).catch(() => {})
  }, [apiUrl, currentUser])
  return (
    // embedded: im Dashboard (Titel steht dort schon in der Kopfzeile, 2026-10-27)
    <section className={embedded ? 'max-w-4xl px-3 py-4 md:px-8 md:py-6 text-fp-silver' : 'mx-auto max-w-4xl px-4 py-6 md:py-10 text-fp-silver'}>
      {!embedded && <h1 className="flex items-center gap-2 text-2xl font-semibold"><Building2 className="w-6 h-6 text-fp-cyan" /> Institutionen</h1>}
      <p className="mt-1 text-sm text-fp-silver/60">Hochschulen, Schulen und Vereine verleihen ihr Equipment intern an Mitglieder – mit eigenem Bereich, Rollen und Buchungen. Keine eigene Website nötig.</p>
      {mine.length > 0 && (
        <div className="mt-6">
          <h2 className="ck-pixelschrift text-sm uppercase tracking-wide text-fp-silver/60">Meine Institutionen</h2>
          <ul className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
            {mine.map(o => <li key={o.id}><OrgListCard org={o} sub={`${o.kind_text} · ${ROLE_TEXT[o.my_role] || (o.my_status === 'requested' ? 'Anfrage offen' : o.my_status === 'domain_pending' ? 'E-Mail-Bestätigung offen' : '')}`} /></li>)}
          </ul>
        </div>
      )}
      <DomainLookupBox />
      {/* Selbst-Anlegen entfernt (2026-10-19): Institutionen bewerben sich, CrewKit-Admins schalten frei */}
      <Link to="/institutionen" className={`${card} mt-6 flex items-center justify-between gap-3 hover:border-fp-cyan`}>
        <span><span className="block font-semibold">Ihr seid eine Hochschule, Schule oder ein Verein?</span>
          <span className="block text-xs text-fp-silver/60">Als Institution bewerben – wir prüfen und richten euren Bereich ein.</span></span>
        <span className="shrink-0 text-sm text-fp-cyan">Mehr ›</span>
      </Link>
      <h2 className="ck-pixelschrift mt-8 text-sm uppercase tracking-wide text-fp-silver/60">Alle Institutionen</h2>
      <ul className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
        {all.map(o => <li key={o.id}><OrgListCard org={o} sub={`${o.kind_text}${o.city ? ` · ${o.city}` : ''}${o.members != null ? ` · ${o.members} ${o.members === 1 ? 'Mitglied' : 'Mitglieder'}` : ''}`} /></li>)}
        {all.length === 0 && <li className="text-sm text-fp-silver/60">Noch keine.</li>}
      </ul>
    </section>
  )
}

export function OrganizationArea() {
  const { slug } = useParams()
  const [params] = useSearchParams()
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser, role: sessionRole } = UserSessionContext()
  const [org, setOrg] = useState(null)
  // ?tab=einstellungen#lizenz: Glocken zur Lizenz führen direkt zur Karte (2026-10-20)
  const [tab, setTab] = useState(params.get('tab') === 'einstellungen' ? 'settings' : 'equipment')
  const [items, setItems] = useState([])
  const [members, setMembers] = useState([])
  const [bookings, setBookings] = useState([])
  const [missing, setMissing] = useState(false)
  // Einladungs-Link öffnet auch versteckte Institutionen (2026-10-29, server core/orgs.py can_view)
  const joinQuery = params.get('join') ? `?join=${encodeURIComponent(params.get('join'))}` : ''
  const load = useCallback(() => {
    call(apiUrl, `orgs/${slug}${joinQuery}`).then(o => {
      setOrg(o)
      call(apiUrl, `orgs/${slug}/equipment${joinQuery}`).then(setItems).catch(() => {})   // öffentliche auch für Gäste
      if (currentUser) {
        if (o.my_role) call(apiUrl, `orgs/${slug}/members`).then(setMembers).catch(() => {})
        if (['owner', 'admin', 'manager'].includes(o.my_role)) call(apiUrl, `orgs/${slug}/bookings`).then(setBookings).catch(() => {})
      }
    }).catch(() => setMissing(true))
  }, [apiUrl, slug, currentUser, joinQuery])
  useEffect(() => { load() }, [load])
  if (missing && !org) return (
    <section className="mx-auto max-w-lg px-4 py-16 text-fp-silver">
      <div className={card}>
        <h1 className="ck-pixelschrift text-xl font-semibold">Institution nicht gefunden</h1>
        <p className="mt-2 text-sm text-fp-silver/70">Die Adresse stimmt nicht, oder die Institution ist nur für {currentUser ? 'Mitglieder' : 'Mitglieder oder angemeldete Nutzer:innen'} sichtbar. Mit einem Einladungs-Link kommst du direkt hinein.</p>
        <p className="mt-4 flex flex-wrap gap-2">
          {!currentUser && <Link to="/login" state={loginState()} className="rounded-lg bg-fp-amber px-4 py-2 text-sm font-medium text-fp-dark">Anmelden</Link>}
          <Link to="/orgs" className="rounded-lg border border-fp-cyan/30 px-4 py-2 text-sm text-fp-cyan">Alle Institutionen</Link>
        </p>
      </div>
    </section>
  )
  if (!org) return null
  const role = org.my_role
  const isAdmin = ['owner', 'admin'].includes(role)
  const isManager = isAdmin || role === 'manager'
  const token = params.get('join')
  const join = async () => { try { const r = await call(apiUrl, `orgs/${slug}/join`, 'POST', { token }); toast.success(r.status === 'active' ? 'Willkommen!' : 'Anfrage gesendet'); load() } catch (err) { toast.error(err.message) } }
  const memberAct = async (m, body) => { try { await call(apiUrl, `orgs/${slug}/members/${m.id}`, 'PATCH', body); load() } catch (err) { toast.error(err.message) } }
  const save = async (body, ok = 'Gespeichert') => { try { await call(apiUrl, `orgs/${slug}`, 'PATCH', body); toast.success(ok); load() } catch (err) { toast.error(err.message) } }
  const staffOnly = org.member_list === 'staff' && !isManager   // Liste nur für Admins + Manager:innen (Privatsphäre)
  const tabs = [['equipment', 'Equipment', Package], ...(role ? [['members', staffOnly ? 'Ansprechpersonen' : 'Mitglieder', Users]] : []), ...(isManager ? [['bookings', 'Buchungen', CalendarCheck]] : []), ...(isAdmin ? [['settings', 'Einstellungen', Settings]] : [])]
  // ?tab=einstellungen zeigte die Einstellungen auch Gästen und Mitgliedern (2026-10-29) -- nur erlaubte Reiter
  const shown = tabs.some(([key]) => key === tab) ? tab : 'equipment'
  return (
    <section className="mx-auto max-w-5xl px-4 py-6 text-fp-silver md:py-10">
      <OrgHero org={org} role={role} />
      <div className="mt-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 basis-full sm:basis-0 sm:flex-1">
          {org.description && <p className="max-w-2xl whitespace-pre-line text-sm text-fp-silver/80">{org.description}</p>}
          <OrgFacts org={org} />
          <p className="mt-2 text-xs text-fp-silver/60">{org.members != null ? `${org.members} ${org.members === 1 ? 'Mitglied' : 'Mitglieder'} · ` : ''}{org.items} {org.items === 1 ? 'Anzeige' : 'Anzeigen'}{role ? ` · du: ${ROLE_TEXT[role]}` : ''}
            {/* Austreten (F7, 2026-10-27): vorher nur „Anfrage zurückziehen“; Gründer:in gibt zuerst die Rolle weiter */}
            {role && role !== 'owner' && org.my_member_id && (
              <button type="button" onClick={() => { if (window.confirm(`${org.name} verlassen? Du siehst danach keine internen Anzeigen mehr.`)) memberAct({ id: org.my_member_id }, { action: 'leave' }) }}
                className="ml-2 text-fp-silver/60 underline hover:text-fp-magenta-50">Austreten</button>
            )}
          </p>
        </div>
        {currentUser && !role && org.my_status === 'blocked' && <span className="rounded-lg border border-fp-silver/30 px-3 py-2 text-sm text-fp-silver/60">Kein Beitritt möglich</span>}
        {currentUser && !role && org.my_status !== 'blocked' && (
          ['requested', 'domain_pending'].includes(org.my_status)
            ? <span className="flex items-center gap-2"><span className="rounded-lg border border-fp-amber/40 px-3 py-2 text-sm text-fp-amber">{org.my_status === 'requested' ? 'Beitritts-Anfrage offen' : 'E-Mail-Bestätigung offen'}</span><button type="button" onClick={() => memberAct({ id: org.my_member_id }, { action: 'leave' })} className="text-xs text-fp-silver/60 underline">zurückziehen</button></span>
            : (token || org.join_policy === 'request') && <button type="button" onClick={join} className="rounded-lg bg-fp-amber px-4 py-2 text-sm font-medium text-fp-dark">{token ? 'Beitreten' : 'Beitritt anfragen'}</button>
        )}
        {!currentUser && <Link to="/login" state={loginState()} className="rounded-lg border border-fp-cyan/30 px-4 py-2 text-sm text-fp-cyan">Anmelden zum Beitreten</Link>}
      </div>
      {currentUser && ((!role && org.my_status !== 'blocked') || org.my_reconfirm_due) && <DomainJoinBox slug={slug} domains={org.domains} renew={!!org.my_reconfirm_due} />}
      <OrgRulesBox rules={org.rules_summary} title={`Ausleih-Regeln von ${org.name}`} className="mt-4" />
      <div className="mt-6 flex flex-wrap gap-2 border-b border-fp-cyan/20">
        {tabs.map(([key, label, Icon]) => (
          <button key={key} type="button" onClick={() => setTab(key)} className={`inline-flex items-center gap-1.5 px-3 py-2 text-sm ${shown === key ? 'border-b-2 border-fp-cyan text-fp-cyan' : 'text-fp-silver/60'}`}><Icon className="w-4 h-4" /> {label}</button>
        ))}
      </div>
      {shown === 'equipment' && (
        <div className="mt-4">
          {isManager && <Link to={`/list_equipment?org=${org.id}`} className="mb-3 inline-flex items-center gap-1 rounded-lg bg-fp-amber px-3 py-2 text-sm font-medium text-fp-dark"><Plus className="w-4 h-4" /> Equipment für {org.name} einstellen</Link>}
          <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {items.map(e => (
              <li key={e.id}><Link to={`/equipment/${e.id}`} className={`${card} flex gap-3 hover:border-fp-cyan`}>
                {e.equipment_image && <img {...imgProps(e.equipment_image, SIZES.thumb)} alt="" className="h-14 w-14 rounded object-cover" />}
                <span><span className="font-medium">{e.name}</span><span className="block text-xs text-fp-silver/60">{e.sub_type || e.type} · {e.org_visibility === 'internal' ? 'nur Mitglieder' : 'öffentlich'}</span></span>
              </Link></li>
            ))}
            {items.length === 0 && <li className="text-sm text-fp-silver/60">{role ? 'Noch kein Equipment.' : 'Keine öffentlichen Anzeigen. Interne Anzeigen sehen nur Mitglieder.'}</li>}
          </ul>
        </div>
      )}
      {shown === 'members' && staffOnly && <p className="mt-4 text-xs text-fp-silver/60">Die Mitgliederliste sehen hier nur Admins und Manager:innen.</p>}
      {shown === 'members' && isAdmin && (
        <details className="mt-4 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 px-4 py-3 text-sm">
          <summary className="cursor-pointer text-fp-cyan">Welche Rolle darf was?</summary>
          <ul className="mt-2 space-y-1 text-xs text-fp-silver/70">
            {ROLE_HELP.map(([r, text]) => <li key={r}><span className="font-medium text-fp-silver">{ROLE_TEXT[r]}:</span> {text}</li>)}
          </ul>
          <p className="mt-2 text-xs text-fp-silver/60">Rolle ändern: beim Mitglied unten die Rolle auswählen.</p>
        </details>
      )}
      {shown === 'members' && (
        <ul className="mt-4 space-y-2">
          {members.map(m => {
            const path = profilePath(m.person.type, m.person.id)
            return (
              <li key={m.id} className={`${card} flex flex-wrap items-center justify-between gap-2 py-3`}>
                <span>{path ? <Link to={path} className="hover:text-fp-cyan">{m.person.name}</Link> : m.person.name} <span className="text-xs text-fp-silver/60">· {ROLE_TEXT[m.role]}{m.status !== 'active' ? ` · ${STATUS_TEXT[m.status] || m.status}` : ''}{m.via_domain ? ` · über @${m.via_domain}` : ''}{m.briefed_at ? ' · eingewiesen' : ''}</span></span>
                {isManager && m.status === 'active' && org.briefing_required && (
                  <button type="button" onClick={() => memberAct(m, { action: m.briefed_at ? 'unbrief' : 'brief' })} className={`rounded-lg border px-2.5 py-1 text-xs ${m.briefed_at ? 'border-fp-silver/30 text-fp-silver/60' : 'border-fp-cyan/40 text-fp-cyan'}`}>{m.briefed_at ? 'Einweisung zurücknehmen' : 'Einweisung eintragen'}</button>
                )}
                {isAdmin && (
                  <span className="flex flex-wrap gap-2">
                    {m.status === 'blocked' && <button type="button" onClick={() => memberAct(m, { action: 'unblock' })} className="rounded-lg border border-fp-silver/30 px-2.5 py-1 text-xs text-fp-silver/60">Sperre aufheben</button>}
                    {['requested', 'domain_pending'].includes(m.status) && <>{m.status === 'requested' && <button type="button" onClick={() => memberAct(m, { action: 'approve' })} className="rounded-lg border border-green-500/40 px-2.5 py-1 text-xs text-green-400">Aufnehmen</button>}<button type="button" onClick={() => memberAct(m, { action: 'reject' })} className="rounded-lg border border-fp-magenta/40 px-2.5 py-1 text-xs text-fp-magenta-50">Ablehnen</button><button type="button" onClick={() => memberAct(m, { action: 'block' })} title="Auch kein Beitritt per E-Mail-Domain mehr" className="rounded-lg border border-fp-silver/30 px-2.5 py-1 text-xs text-fp-silver/60">Sperren</button></>}
                    {m.status === 'active' && m.role !== 'owner' && (role === 'owner' || m.role !== 'admin') && (
                      <>
                        {/* Admins ernennen/ändern nur die Gründer:in (Server prüft mit); Gründer:in kann die eigene Rolle weitergeben */}
                        <select value={m.role} aria-label={`Rolle von ${m.person.name}`} onChange={(e) => {
                          const next = e.target.value
                          if (next === 'owner' && !window.confirm(`Gründer-Rolle an ${m.person.name} weitergeben? Du wirst dann Admin.`)) return
                          memberAct(m, { action: 'role', role: next })
                        }} className={`${field} py-1 text-xs`}>
                          {(role === 'owner' ? ['owner', 'admin', 'manager', 'member'] : ['manager', 'member']).map(r => <option key={r} value={r}>{r === 'owner' ? 'Gründer:in (weitergeben)' : ROLE_TEXT[r]}</option>)}
                        </select>
                        <button type="button" onClick={() => memberAct(m, { action: 'remove' })} title="Die Person kann danach nicht von selbst wieder beitreten" className="rounded-lg border border-fp-silver/30 px-2.5 py-1 text-xs text-fp-silver/60">Entfernen</button>
                      </>
                    )}
                  </span>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {shown === 'bookings' && (
        <ul className="mt-4 space-y-2">
          {bookings.map(b => (
            <li key={b.id} className={`${card} flex flex-wrap items-center justify-between gap-2 py-3 text-sm`}>
              <span><Link to={`/handle/agreements/${b.id}`} className="font-medium hover:text-fp-cyan">{b.equipment}</Link> <span className="text-xs text-fp-silver/60">· {b.renter.name} · {b.start} – {b.end}</span></span>
              <span className="text-xs text-fp-silver/60">{b.owner_decision === 'pending' && b.status === 'in-progress' ? 'wartet auf Zusage' : b.status}</span>
            </li>
          ))}
          {bookings.length === 0 && <li className="text-sm text-fp-silver/60">Noch keine Buchungen.</li>}
        </ul>
      )}
      {shown === 'settings' && (
        <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-2">
          <OrgAppearanceCard org={org} save={save} />
          <OrgVisibilityCard org={org} save={save} />
          <div className={card}>
            <h2 className="ck-pixelschrift font-semibold">Mitglieder einladen</h2>
            <p className="mt-1 text-xs text-fp-silver/60">Wer den Link hat, wird sofort Mitglied. Teile ihn z. B. im Uni-Verteiler. Ohne Link: {org.join_policy === 'request' ? 'Beitritt anfragen (du bestätigst)' : 'kein Beitritt'}.</p>
            {org.invite_path && <button type="button" onClick={() => { navigator.clipboard?.writeText(`${window.location.origin}${org.invite_path}`); toast.success('Einladungs-Link kopiert') }} className="mt-2 inline-flex items-center gap-1 rounded-lg border border-fp-cyan/30 px-2.5 py-1 text-xs text-fp-cyan"><Copy className="w-3.5 h-3.5" /> Link kopieren</button>}
            <button type="button" onClick={() => save({ new_invite_link: true }, 'Neuer Link – der alte gilt nicht mehr')} className="ml-2 mt-2 rounded-lg border border-fp-silver/30 px-2.5 py-1 text-xs text-fp-silver/60">Link erneuern</button>
            <label className="mt-3 block text-sm">Beitritt ohne Link
              <select value={org.join_policy} onChange={(e) => save({ join_policy: e.target.value })} className={`mt-1 block w-full ${field}`}>
                <option value="request">Anfragen erlaubt (Admin bestätigt)</option>
                <option value="invite">Nur mit Einladungs-Link</option>
              </select>
            </label>
          </div>
          <div className={card}>
            <h2 className="ck-pixelschrift font-semibold">Buchungen</h2>
            <label className="mt-2 block text-sm">Anfragen von Mitgliedern
              <select value={org.booking_approval} onChange={(e) => save({ booking_approval: e.target.value })} className={`mt-1 block w-full ${field}`}>
                <option value="manager">Manager:in nimmt an</option>
                <option value="auto">Automatisch annehmen</option>
              </select>
            </label>
            <p className="mt-2 text-xs text-fp-silver/60">Manager:innen bekommen die Glocken und handeln in den Ausleihen für die Institution (annehmen, Übergabe, Rückgabe).</p>
          </div>
          <PrivacyCard org={org} save={save} />
          <OrgRulesCard org={org} save={save} />
          <OrgDomainsCard slug={slug} />
          <LicenseCard org={org} slug={slug} card={card} onChanged={load} />
          {/* CrewKit-Admins gelten hier als Gründer:in, lösen aber nicht im Namen anderer auf (dafür: Sperren im Admin-Bereich) */}
          {role === 'owner' && sessionRole !== 'admin' && <DissolveCard org={org} slug={slug} />}
        </div>
      )}
    </section>
  )
}
