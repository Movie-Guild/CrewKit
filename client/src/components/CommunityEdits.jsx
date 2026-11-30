import React, { useCallback, useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import { Camera, Check, ClipboardList, Pencil, X } from 'lucide-react'
import ApiUrlContext from '../Api'
import { uploadImage } from '../CloudComponents/uploadImage'
import { useConfirm } from './ConfirmDialog'
import { profilePath } from '../utils/links'
import { getCookie } from '../utils/apiRequest'
import { CaseThread } from './CaseTimeline'
import { imgProps, SIZES } from '../utils/images'
import { UserSessionContext } from '../UserComponents/SessionContext'
import { InfoSheet, OptOutHint } from './Rankings'

// Community-Drehorte gemeinsam pflegen (2026-10-06, Wikipedia-Prinzip, server/core/community.py):
// - jedes Mitglied: „Änderung vorschlagen“ (mit Begründung/Quelle)
// - Admins + Mitglieder mit hohem Community-Score: direkt bearbeiten, Vorschläge annehmen,
//   ändern & annehmen oder ablehnen (den eigenen prüft jemand anderes)
async function send(apiUrl, url, body) {
  const r = await fetch(`${apiUrl}${url}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
    credentials: 'include',
    body: JSON.stringify(body),
  })
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.error || 'Hat nicht geklappt')
  return data
}

const FIELD_LABEL = {
  name: 'Name', description: 'Beschreibung', address: 'Adresse', city: 'Ort', postal_code: 'PLZ', state: 'Bundesland',
  add_images: 'Neue Fotos', opening_hours: 'Nutzungszeiten', permit: 'Drehgenehmigung', permit_rules: 'Ohne Genehmigung erlaubt',
  house_rules: 'Hausregeln', sources: 'Quellen', noise: 'Umgebungslärm', power: 'Strom', parking_spots: 'Parkplätze',
}
const STATUS = { open: 'offen', accepted: 'angenommen', modified: 'geändert angenommen', rejected: 'abgelehnt' }
const field = 'w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan'

function ChangeList({ changes }) {
  const rows = []
  Object.entries(changes || {}).forEach(([k, v]) => {
    if (k === 'place_details') Object.entries(v || {}).forEach(([pk, pv]) => rows.push([pk, pv]))
    else rows.push([k, v])
  })
  return (
    <ul className="mt-1 space-y-1 text-xs">
      {rows.map(([k, v]) => (
        <li key={k} className="text-fp-silver/80">
          <span className="text-fp-silver/60">{FIELD_LABEL[k] || k}:</span>{' '}
          {k === 'add_images'
            ? <span className="inline-flex gap-1 align-middle">{(v || []).map(u => <img key={u} {...imgProps(u, SIZES.thumb)} alt="" className="h-10 w-10 rounded object-cover" />)}</span>
            : <span className="whitespace-pre-line">{String(v)}</span>}
        </li>
      ))}
    </ul>
  )
}

// Formular: Vorschlag machen ODER (prüfend) ändern & annehmen
function SuggestForm({ equipment, initial, title, submitLabel, needNote = true, onSubmit, onClose }) {
  const apiUrl = useContext(ApiUrlContext)
  const pd = equipment.place_details || {}
  const init = initial || {}
  const ipd = init.place_details || {}
  const [v, setV] = useState({
    description: init.description ?? equipment.description ?? '',
    address: init.address ?? equipment.address ?? '',
    opening_hours: ipd.opening_hours ?? pd.opening_hours ?? '',
    permit_rules: ipd.permit_rules ?? pd.permit_rules ?? '',
    house_rules: ipd.house_rules ?? pd.house_rules ?? '',
    sources: ipd.sources ?? pd.sources ?? '',
    noise: ipd.noise ?? pd.noise ?? '',
    add_images: init.add_images || [],
    note: '',
  })
  const [busy, setBusy] = useState(false)
  const set = (k, val) => setV(prev => ({ ...prev, [k]: val }))

  const addPhoto = async (e) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    try {
      const url = await uploadImage(apiUrl, file, 'equipment')
      setV(prev => ({ ...prev, add_images: [...prev.add_images, url].slice(0, 4) }))
    } catch (err) { toast.error(err.message) }
  }

  const submit = async () => {
    const changes = {}
    if (v.description !== (equipment.description || '')) changes.description = v.description
    if (v.address !== (equipment.address || '')) changes.address = v.address
    const place = {}
    ;['opening_hours', 'permit_rules', 'house_rules', 'sources', 'noise'].forEach(k => {
      if ((v[k] || '') !== (pd[k] || '')) place[k] = v[k] || null
    })
    if (Object.keys(place).length) changes.place_details = place
    if (v.add_images.length) changes.add_images = v.add_images
    if (!Object.keys(changes).length) return toast.warn('Du hast noch nichts geändert')
    if (needNote && v.note.trim().length < 5) return toast.warn('Bitte schreib kurz, warum (z. B. Quelle oder eigener Besuch)')
    setBusy(true)
    try { await onSubmit(changes, v.note.trim()) } catch (err) { toast.error(err.message, { autoClose: 5000 }) } finally { setBusy(false) }
  }

  return (
    <div className="fixed inset-0 z-50 bg-fp-dark/80 overflow-y-auto px-4 py-8" onClick={onClose}>
      <div role="dialog" aria-modal="true" className="mx-auto w-full max-w-lg rounded-lg border border-fp-cyan/30 bg-fp-dark-50 p-6" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between">
          <h3 className="text-lg font-semibold text-fp-silver">{title}</h3>
          <button type="button" onClick={onClose} aria-label="Schließen" className="text-fp-silver/60 hover:text-fp-magenta-50"><X className="w-5 h-5" /></button>
        </div>
        <p className="mt-1 text-xs text-fp-silver/60">Ändere nur, was nicht (mehr) stimmt. Bei Regeln bitte eine offizielle Quelle angeben.</p>
        <div className="mt-4 space-y-3">
          <label className="block text-sm text-fp-silver/80">Beschreibung
            <textarea rows={4} value={v.description} onChange={(e) => set('description', e.target.value)} className={`mt-1 ${field}`} />
          </label>
          <label className="block text-sm text-fp-silver/80">Adresse / Treffpunkt
            <input value={v.address} onChange={(e) => set('address', e.target.value)} className={`mt-1 ${field}`} />
          </label>
          <label className="block text-sm text-fp-silver/80">Ohne Genehmigung erlaubt
            <textarea rows={3} value={v.permit_rules} onChange={(e) => set('permit_rules', e.target.value)} className={`mt-1 ${field}`} />
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="block text-sm text-fp-silver/80">Nutzungszeiten
              <input value={v.opening_hours} onChange={(e) => set('opening_hours', e.target.value)} className={`mt-1 ${field}`} />
            </label>
            <label className="block text-sm text-fp-silver/80">Umgebungslärm
              <select value={v.noise} onChange={(e) => set('noise', e.target.value)} className={`mt-1 ${field}`}>
                <option value="">– keine Angabe –</option>
                {['ruhig', 'mittel', 'laut'].map(x => <option key={x} value={x}>{x}</option>)}
              </select>
            </label>
          </div>
          <label className="block text-sm text-fp-silver/80">Hausregeln
            <textarea rows={2} value={v.house_rules} onChange={(e) => set('house_rules', e.target.value)} className={`mt-1 ${field}`} />
          </label>
          <label className="block text-sm text-fp-silver/80">Quellen (eine pro Zeile)
            <textarea rows={2} value={v.sources} onChange={(e) => set('sources', e.target.value)} className={`mt-1 ${field}`} />
          </label>
          <div>
            <p className="text-sm text-fp-silver/80">Neue Fotos (nur eigene oder lizenzfreie)</p>
            <div className="mt-1 flex flex-wrap gap-2">
              {v.add_images.map(u => <img key={u} {...imgProps(u, SIZES.thumb)} alt="" className="h-16 w-16 rounded object-cover" />)}
              {v.add_images.length < 4 && (
                <label className="flex h-16 w-16 cursor-pointer flex-col items-center justify-center rounded border border-dashed border-fp-cyan/40 text-[11px] text-fp-cyan">
                  <Camera className="w-4 h-4" /> Foto
                  <input type="file" accept="image/*" className="hidden" onChange={addPhoto} />
                </label>
              )}
            </div>
          </div>
          {needNote && (
            <label className="block text-sm text-fp-silver/80">Warum? (Pflicht – z. B. „War am 01.10. dort“ oder Link zur Quelle)
              <input value={v.note} maxLength={500} onChange={(e) => set('note', e.target.value)} className={`mt-1 ${field}`} />
            </label>
          )}
        </div>
        <div className="mt-5 flex justify-end gap-3">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg border border-fp-cyan/30 text-sm text-fp-silver">Abbrechen</button>
          <button type="button" onClick={submit} disabled={busy} className="px-4 py-2 rounded-lg bg-fp-amber text-sm font-medium text-fp-dark disabled:opacity-50">{submitLabel}</button>
        </div>
      </div>
    </div>
  )
}

// Eine Vorschlags-Karte (mit Prüf-Knöpfen, wenn canReview)
export function SuggestionCard({ s, equipment, canReview, onDone }) {
  const apiUrl = useContext(ApiUrlContext)
  const [dialog, ask] = useConfirm()
  const [modify, setModify] = useState(false)
  const decide = async (body, success) => {
    try { await send(apiUrl, `community/suggestions/${s.id}/decide`, body); toast.success(success); onDone && onDone() } catch (err) { toast.error(err.message, { autoClose: 5000 }) }
  }
  const reject = async () => {
    const note = await ask({ title: 'Vorschlag ablehnen', text: 'Bitte begründe kurz. Die vorschlagende Person bekommt Bescheid.', input: { placeholder: 'z. B. Quelle nennt das nicht', minLength: 5 }, confirmLabel: 'Ablehnen', cancelLabel: 'Abbrechen' })
    if (note) decide({ action: 'reject', note }, 'Abgelehnt')
  }
  const proposerPath = profilePath(s.proposer?.type, s.proposer?.id)
  return (
    <li className="rounded-lg border border-fp-silver/15 bg-fp-dark p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-fp-silver">
          {equipment ? null : s.equipment_name && <Link to={`/equipment/${s.equipment_id}`} className="font-medium text-fp-cyan hover:text-fp-amber">{s.equipment_name}</Link>}
          {' '}<span className="text-xs text-fp-silver/60">von {proposerPath ? <Link to={proposerPath} className="text-fp-cyan hover:text-fp-amber">{s.proposer?.name}</Link> : s.proposer?.name} · {new Date(s.created_at).toLocaleDateString('de-DE')}</span>
        </span>
        <span className={`text-xs ${s.status === 'open' ? 'text-fp-amber' : s.status === 'rejected' ? 'text-fp-magenta-50' : 'text-green-400'}`}>{STATUS[s.status]}</span>
      </div>
      <ChangeList changes={s.applied_changes || s.changes} />
      {s.note && <p className="mt-1 text-xs italic text-fp-silver/60">Begründung: {s.note}</p>}
      {s.review_note && <p className="mt-1 text-xs text-fp-silver/60">Prüfung: {s.review_note}</p>}
      {canReview && s.status === 'open' && (
        <div className="mt-2 flex flex-wrap gap-2">
          <button type="button" onClick={() => decide({ action: 'accept' }, 'Angenommen')} className="inline-flex items-center gap-1 rounded-lg border border-green-500/40 px-2.5 py-1 text-xs text-green-400"><Check className="w-3.5 h-3.5" /> Annehmen</button>
          {equipment && <button type="button" onClick={() => setModify(true)} className="inline-flex items-center gap-1 rounded-lg border border-fp-cyan/30 px-2.5 py-1 text-xs text-fp-cyan"><Pencil className="w-3.5 h-3.5" /> Ändern & annehmen</button>}
          <button type="button" onClick={reject} className="rounded-lg border border-fp-magenta/40 px-2.5 py-1 text-xs text-fp-magenta-50">Ablehnen</button>
        </div>
      )}
      {modify && (
        <SuggestForm equipment={equipment} initial={s.changes} title="Vorschlag ändern & annehmen" submitLabel="Übernehmen" needNote={false}
          onClose={() => setModify(false)}
          onSubmit={async (changes) => { await send(apiUrl, `community/suggestions/${s.id}/decide`, { action: 'modify', changes, note: 'angepasst' }); toast.success('Angepasst übernommen'); setModify(false); onDone && onDone() }} />
      )}
      {dialog}
    </li>
  )
}

// Auf der Seite eines Community-Drehorts
export function CommunityEditPanel({ equipment, loggedIn, onUpdated }) {
  const apiUrl = useContext(ApiUrlContext)
  const [me, setMe] = useState(null)
  const [list, setList] = useState(null)
  const [form, setForm] = useState(false)
  const load = useCallback(() => {
    if (!loggedIn) return
    fetch(`${apiUrl}community/me`, { credentials: 'include' }).then(r => (r.ok ? r.json() : null)).then(setMe).catch(() => {})
    fetch(`${apiUrl}equipment/${equipment.id}/suggestions`, { credentials: 'include' }).then(r => (r.ok ? r.json() : null)).then(setList).catch(() => {})
  }, [apiUrl, equipment.id, loggedIn])
  useEffect(() => { load() }, [load])
  if (!loggedIn) return null
  const trusted = me?.trusted
  const suggestions = list?.suggestions || []
  const open = suggestions.filter(s => s.status === 'open')

  return (
    <div className="mt-6 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-2 font-semibold text-fp-silver"><ClipboardList className="w-4 h-4 text-fp-cyan" /> Diesen Ort gemeinsam pflegen</p>
        <div className="flex flex-wrap gap-2">
          {trusted && <Link to={`/equipment/${equipment.id}/edit`} className="rounded-lg border border-fp-cyan/30 px-2.5 py-1 text-xs text-fp-cyan hover:bg-fp-cyan/10">Direkt bearbeiten</Link>}
          <button type="button" onClick={() => setForm(true)} className="rounded-lg border border-fp-amber/40 px-2.5 py-1 text-xs text-fp-amber hover:bg-fp-amber/10">✏️ Änderung vorschlagen</button>
        </div>
      </div>
      <p className="mt-1 text-xs text-fp-silver/60">
        Wie bei Wikipedia: Jede:r kann Änderungen vorschlagen. Prüfen und direkt bearbeiten dürfen die Moderation und Mitglieder mit hohem Community-Score
        {me && !me.admin && me.score !== null ? ` (du: ${me.score} von ${me.trusted_score} Punkten)` : ''}.
        {trusted && <> <Link to="/community/pruefen" className="text-fp-cyan hover:text-fp-amber underline underline-offset-2">Alle offenen Vorschläge prüfen{me?.open_suggestions ? ` (${me.open_suggestions})` : ''} →</Link></>}
      </p>
      {suggestions.length > 0 && (
        <>
          <p className="mt-3 text-xs uppercase tracking-wide text-fp-silver/60">{trusted ? `Vorschläge (${open.length} offen)` : 'Deine Vorschläge'}</p>
          <ul className="mt-2 space-y-2">
            {suggestions.slice(0, 10).map(s => <SuggestionCard key={s.id} s={s} equipment={equipment} canReview={list?.can_review} onDone={() => { load(); onUpdated && onUpdated() }} />)}
          </ul>
        </>
      )}
      {form && (
        <SuggestForm equipment={equipment} title="Änderung vorschlagen" submitLabel="Vorschlag senden" onClose={() => setForm(false)}
          onSubmit={async (changes, note) => { await send(apiUrl, `equipment/${equipment.id}/suggestions`, { changes, note }); toast.success('Danke! Dein Vorschlag wird geprüft.'); setForm(false); load() }} />
      )}
    </div>
  )
}

// Seite /community/pruefen: Warteschlange für Vertrauenswürdige
export function CommunityReviewQueue() {
  const apiUrl = useContext(ApiUrlContext)
  const [rows, setRows] = useState(null)
  const [error, setError] = useState(null)
  const load = useCallback(() => {
    fetch(`${apiUrl}community/suggestions?status=open`, { credentials: 'include' })
      .then(async r => { const d = await r.json().catch(() => null); if (!r.ok) throw new Error(d?.error || 'Kein Zugriff'); return d })
      .then(setRows).catch(err => setError(err.message))
  }, [apiUrl])
  useEffect(() => { load() }, [load])
  return (
    <section className="mx-auto max-w-3xl px-4 py-10">
      <h1 className="ck-pixelschrift text-2xl font-semibold text-fp-silver">Community-Drehorte: Vorschläge prüfen</h1>
      <p className="mt-1 text-sm text-fp-silver/60">Nimm Vorschläge an, wenn sie stimmen und eine Quelle haben. „Ändern & annehmen“ geht auf der Seite des Ortes.</p>
      {error && <p className="mt-6 text-fp-magenta-50">{error}</p>}
      {rows && rows.length === 0 && <p className="mt-6 text-fp-silver/60">Gerade gibt es nichts zu prüfen. 🎉</p>}
      {rows && rows.length > 0 && (
        <ul className="mt-6 space-y-3">{rows.map(s => <SuggestionCard key={s.id} s={s} canReview onDone={load} />)}</ul>
      )}
    </section>
  )
}

// Wanderpokale (für Startseite/Drehorte)
export function TravelingAwards() {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser } = UserSessionContext()
  const [awards, setAwards] = useState(null)
  const [open, setOpen] = useState(null)   // Erklär-Fenster beim Antippen (Gründer 2026-10-28)
  useEffect(() => {
    fetch(`${apiUrl}community/awards`, { credentials: 'include' }).then(r => (r.ok ? r.json() : null)).then(setAwards).catch(() => {})
  }, [apiUrl])
  const held = (awards || []).filter(a => a.holder)
  if (!held.length) return null
  const target = (a) => (a.holder.type === 'equipment' ? `/equipment/${a.holder.id}` : profilePath(a.holder.type, a.holder.id))
  return (
    <div className="flex flex-wrap gap-2">
      {held.map(a => (
        <button key={a.kind} type="button" onClick={() => setOpen(a)}
          className="inline-flex items-center gap-1.5 rounded-full border border-fp-amber/40 bg-fp-amber/10 px-3 py-1 text-xs text-fp-amber hover:border-fp-amber">
          {a.emoji} <span className="font-medium">{a.name}:</span> {a.holder.name}
        </button>
      ))}
      {open && (
        <InfoSheet title={`${open.emoji} ${open.name}`} onClose={() => setOpen(null)}
          actions={<>
            {currentUser && <Link to="/ranglisten" onClick={() => setOpen(null)} className="rounded-lg border border-fp-cyan/30 px-3 py-2 text-sm text-fp-cyan">Ranglisten</Link>}
            <Link to={target(open)} onClick={() => setOpen(null)} className="rounded-lg bg-fp-amber px-3 py-2 text-sm font-medium text-fp-dark">
              {open.holder.type === 'equipment' ? 'Zur Anzeige' : 'Zum Profil'}
            </Link>
          </>}>
          <p>Zurzeit: <strong>{open.holder.name}</strong>{open.score != null ? ` (${open.score} Punkte)` : ''}.</p>
          <p>{open.hint}</p>
          <p>Ein Wanderpokal hat immer nur einen Halter. Neu berechnet wird einmal am Tag.</p>
          <p><strong>Wer sieht ihn?</strong> Alle Besucher:innen auf der Startseite und in Entdecken – Gäste sehen bei Personen nur Vorname und Initial.</p>
          <OptOutHint />
        </InfoSheet>
      )}
    </div>
  )
}

// Eigenen Drehort der Community vorschlagen (2026-10-19, server routes/equipment.py EquipmentPublishToCommunity).
// Ein CrewKit-Admin prüft Zugang, Regeln und Quelle. Vorher wurde jeder Ort sofort "öffentlich, ohne Genehmigung" --
// auch Privatgrund, und die Adresse war sofort für alle sichtbar.
export function CommunityProposeBox({ equipment, onChange }) {
  const apiUrl = useContext(ApiUrlContext)
  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({ permit_rules: '', sources: '', public_access: false, address_public_ok: false })
  const [busy, setBusy] = useState(false)
  const req = equipment.community_request || {}
  const status = equipment.community_status
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await send(apiUrl, `equipment/${equipment.id}/publish-to-community`, form)
      toast.success('Vorschlag gesendet – ein Admin prüft ihn.')
      onChange({ community_status: 'pending', community_request: { ...form, requested_at: new Date().toISOString() } })
      setOpen(false)
    } catch (err) { toast.error(err.message) } finally { setBusy(false) }
  }
  const ok = form.public_access && form.address_public_ok && form.permit_rules.trim().length >= 30 && form.sources.includes('https://')
  return (
    <div className="mt-6 rounded-lg border border-fp-magenta/20 bg-fp-dark-50 p-4 text-sm">
      <p className="font-semibold text-fp-silver">Als Community-Drehort vorschlagen</p>
      {status === 'pending' ? (<>
        <p className="mt-1 text-fp-amber">Vorschlag liegt zur Prüfung vor. Du bekommst eine Glocke.</p>
        {/* Rückfragen der Moderation hängen am Vorschlag (2026-10-20) */}
        <CaseThread caseType="community_request" caseId={equipment.id} title="Rückfragen der Moderation" emptyText="Bisher keine Rückfragen." className="mt-2" />
      </>) : (
        <>
          <p className="mt-1 text-fp-silver/60">Nur für Orte, die <strong>öffentlich zugänglich</strong> sind und an denen kleine Drehs laut einer <strong>offiziellen Quelle</strong> (Stadt, Betreiber) ohne Genehmigung erlaubt sind. Ein Admin prüft. Danach pflegt die Community den Ort.</p>
          {status === 'rejected' && req.decision_note && <p className="mt-2 text-fp-magenta-50">Letzter Vorschlag abgelehnt: {req.decision_note}</p>}
          {!open ? (
            <button type="button" onClick={() => setOpen(true)} className="mt-3 rounded-lg border border-fp-magenta/30 bg-fp-magenta/20 px-4 py-2 font-medium text-fp-magenta-50">Vorschlagen</button>
          ) : (
            <form onSubmit={submit} className="mt-3 space-y-3">
              <label className="block">Was ist ohne Genehmigung erlaubt? (mind. 30 Zeichen)
                <textarea rows={3} maxLength={1500} value={form.permit_rules} onChange={(e) => setForm(f => ({ ...f, permit_rules: e.target.value }))}
                  placeholder="z. B. Laut Stadt: private, nicht-kommerzielle Aufnahmen ohne Aufbauten erlaubt; Drohnen verboten." className={`mt-1 ${field}`} />
              </label>
              <label className="block">Quelle(n) – Link zu Stadt oder Betreiber, eine pro Zeile
                <textarea rows={2} maxLength={1500} value={form.sources} onChange={(e) => setForm(f => ({ ...f, sources: e.target.value }))}
                  placeholder="https://…" className={`mt-1 ${field}`} />
              </label>
              <label className="flex items-start gap-2"><input type="checkbox" checked={form.public_access} onChange={(e) => setForm(f => ({ ...f, public_access: e.target.checked }))} className="mt-1" /> Der Ort ist ohne Anmeldung öffentlich zugänglich (kein Privatgrund).</label>
              <label className="flex items-start gap-2"><input type="checkbox" checked={form.address_public_ok} onChange={(e) => setForm(f => ({ ...f, address_public_ok: e.target.checked }))} className="mt-1" /> Adresse und genauer Pin dürfen danach öffentlich sein. Ich verliere die Kontrolle über die Anzeige.</label>
              <div className="flex gap-2">
                <button type="submit" disabled={!ok || busy} className="rounded-lg bg-fp-magenta-200 px-4 py-2 font-medium text-white disabled:opacity-50">{busy ? 'Sendet…' : 'Vorschlag senden'}</button>
                <button type="button" onClick={() => setOpen(false)} className="rounded-lg border border-fp-silver/30 px-4 py-2 text-fp-silver/70">Abbrechen</button>
              </div>
            </form>
          )}
        </>
      )}
    </div>
  )
}
