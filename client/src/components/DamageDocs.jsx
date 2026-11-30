import React, { useCallback, useContext, useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { AlertTriangle, Camera, CheckCircle2, ChevronDown, ChevronUp, Plus, Trash2, Wrench, X } from 'lucide-react'
import ApiUrlContext from '../Api'
import { uploadImage } from '../CloudComponents/uploadImage'
import { useConfirm } from './ConfirmDialog'
import { getCookie } from '../utils/apiRequest'
import { imgProps, SIZES } from '../utils/images'

// Dokumentierte Schäden (2026-10-06, Vorbild MILES „Vorschäden“, server/core/damages.py).
// - DamageList: bei der Anzeige (öffentlich), Anbieter:in dokumentiert / ändert / markiert als behoben
// - AgreementDamages: in der Ausleihe, Mieter:in meldet Vorschäden bis kurz nach der Übergabe,
//   Anbieter:in bestätigt oder bestreitet
// - DraftDamages: beim Einstellen einer Anzeige (wird nach dem Speichern hochgeladen)

export const KINDS = [
  ['kratzer', 'Kratzer'], ['delle', 'Delle/Beule'], ['riss', 'Riss/Bruch'], ['funktion', 'Funktionsfehler'],
  ['fehlt', 'Teil fehlt'], ['verschmutzung', 'Verschmutzung/Flecken'], ['sonstiges', 'Sonstiges'],
]
export const SEVERITY = [
  ['optisch', 'Nur optisch – Funktion nicht betroffen'],
  ['leicht', 'Funktion leicht eingeschränkt'],
  ['stark', 'Funktion stark eingeschränkt'],
]
const SEVERITY_TONE = {
  optisch: 'border-fp-cyan/30 text-fp-cyan', leicht: 'border-fp-amber/40 text-fp-amber', stark: 'border-fp-magenta/40 text-fp-magenta-50',
}
const STATUS_TONE = { pending: 'text-fp-amber', disputed: 'text-fp-magenta-50', repaired: 'text-green-400', active: 'text-fp-silver/60' }
const field = 'w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan'
const day = (v) => (v ? new Date(v).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '')

async function send(apiUrl, url, method, body) {
  const r = await fetch(`${apiUrl}${url}`, {
    method,
    headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
    credentials: 'include',
    body: body ? JSON.stringify(body) : undefined,
  })
  const data = r.status === 204 ? {} : await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.error || 'Hat nicht geklappt')
  return data
}

const EMPTY = { title: '', part: '', kind: '', severity: '', usage_note: '', description: '', unit: '', photos: [] }

// Formular (Anlegen, Melden, Ändern). onSubmit(werte) liefert ein Promise.
export function DamageForm({ initial, title, intro, submitLabel = 'Speichern', onSubmit, onClose, showUnit = false }) {
  const apiUrl = useContext(ApiUrlContext)
  const [v, setV] = useState({ ...EMPTY, ...(initial || {}) })
  const [busy, setBusy] = useState(false)
  const [uploading, setUploading] = useState(false)
  const set = (k, val) => setV(prev => ({ ...prev, [k]: val }))

  const addPhoto = async (e, kind) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    if (v.photos.length >= 6) { toast.warn('Höchstens 6 Fotos'); return }
    setUploading(true)
    try {
      const url = await uploadImage(apiUrl, file, 'damage')
      setV(prev => ({ ...prev, photos: [...prev.photos, { url, kind }] }))
    } catch (err) {
      toast.error(err.message || 'Upload fehlgeschlagen')
    } finally {
      setUploading(false)
    }
  }

  const submit = async () => {
    if (v.title.trim().length < 3) return toast.warn('Bitte kurz beschreiben, was es ist (mind. 3 Zeichen)')
    if (!v.kind || !v.severity) return toast.warn('Bitte Art und Schwere wählen')
    if (v.severity !== 'optisch' && !v.usage_note.trim()) return toast.warn('Bitte schreib, was nicht geht oder worauf man achten muss')
    if (!v.photos.some(p => p.kind === 'closeup')) return toast.warn('Bitte füge mindestens eine Nahaufnahme hinzu')
    setBusy(true)
    try {
      await onSubmit(v)
    } catch (err) {
      toast.error(err.message, { autoClose: 5000 })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 bg-fp-dark/80 overflow-y-auto px-4 py-8" onClick={onClose}>
      <div role="dialog" aria-modal="true" className="mx-auto w-full max-w-lg rounded-lg border border-fp-cyan/30 bg-fp-dark-50 p-6 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between">
          <h3 className="text-lg font-semibold text-fp-silver">{title}</h3>
          <button type="button" onClick={onClose} className="text-fp-silver/60 hover:text-fp-magenta-50" aria-label="Schließen"><X className="w-5 h-5" /></button>
        </div>
        {intro && <p className="mt-1 text-xs text-fp-silver/60">{intro}</p>}
        <div className="mt-4 space-y-3">
          <label className="block text-sm text-fp-silver/80">Was ist es? (kurz)
            <input value={v.title} maxLength={120} onChange={(e) => set('title', e.target.value)} placeholder="z. B. Kratzer am Klappdisplay" className={`mt-1 ${field}`} />
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="block text-sm text-fp-silver/80">Art
              <select value={v.kind} onChange={(e) => set('kind', e.target.value)} className={`mt-1 ${field}`}>
                <option value="">– bitte wählen –</option>
                {KINDS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
            </label>
            <label className="block text-sm text-fp-silver/80">Wo genau? (Bauteil/Stelle)
              <input value={v.part} maxLength={80} onChange={(e) => set('part', e.target.value)} placeholder="z. B. Gehäuse links, Frontlinse" className={`mt-1 ${field}`} />
            </label>
          </div>
          <fieldset>
            <legend className="text-sm text-fp-silver/80">Wie schwer?</legend>
            <div className="mt-1 grid gap-1.5">
              {SEVERITY.map(([k, l]) => (
                <label key={k} className={`flex items-center gap-2 rounded-lg border px-3 py-1.5 text-sm cursor-pointer ${v.severity === k ? SEVERITY_TONE[k] : 'border-fp-silver/20 text-fp-silver/70'}`}>
                  <input type="radio" name="severity" checked={v.severity === k} onChange={() => set('severity', k)} className="accent-fp-cyan" /> {l}
                </label>
              ))}
            </div>
          </fieldset>
          {v.severity && v.severity !== 'optisch' && (
            <label className="block text-sm text-fp-silver/80">Was geht nicht / worauf muss man achten?
              <input value={v.usage_note} maxLength={300} onChange={(e) => set('usage_note', e.target.value)} placeholder="z. B. Autofokus pumpt bei wenig Licht" className={`mt-1 ${field}`} />
            </label>
          )}
          {showUnit && (
            <label className="block text-sm text-fp-silver/80">Welches Stück? (bei mehreren, z. B. Seriennummer)
              <input value={v.unit} maxLength={80} onChange={(e) => set('unit', e.target.value)} className={`mt-1 ${field}`} />
            </label>
          )}
          <label className="block text-sm text-fp-silver/80">Mehr Details (freiwillig)
            <textarea value={v.description} maxLength={1000} rows={2} onChange={(e) => set('description', e.target.value)} className={`mt-1 ${field}`} />
          </label>
          <div>
            <p className="text-sm text-fp-silver/80">Fotos (1–6)</p>
            <p className="text-xs text-fp-silver/60">Mindestens eine <strong>Nahaufnahme</strong> vom Schaden. Gut ist zusätzlich eine <strong>Gesamtansicht</strong>, auf der man das Gerät erkennt (z. B. mit Seriennummer).</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {v.photos.map((p, i) => (
                <div key={p.url} className="relative">
                  <img {...imgProps(p.url, SIZES.thumb)} alt="" className="h-20 w-20 rounded-lg object-cover border border-fp-cyan/20" />
                  <span className="absolute bottom-0 left-0 right-0 bg-fp-dark/80 text-[10px] text-center text-fp-silver">{p.kind === 'overview' ? 'Gesamt' : 'Nah'}</span>
                  <button type="button" onClick={() => setV(prev => ({ ...prev, photos: prev.photos.filter((_, j) => j !== i) }))}
                    className="absolute -top-2 -right-2 rounded-full bg-fp-magenta-200 p-0.5 text-white" aria-label="Foto entfernen"><X className="w-3 h-3" /></button>
                </div>
              ))}
              {v.photos.length < 6 && ['closeup', 'overview'].map(kind => (
                <label key={kind} className="flex h-20 w-20 cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-fp-cyan/40 text-[11px] text-fp-cyan hover:bg-fp-cyan/10">
                  <Camera className="w-4 h-4" /> {kind === 'closeup' ? '+ Nah' : '+ Gesamt'}
                  <input type="file" accept="image/*" capture="environment" className="hidden" onChange={(e) => addPhoto(e, kind)} disabled={uploading} />
                </label>
              ))}
            </div>
            {uploading && <p className="mt-1 text-xs text-fp-silver/60">Wird hochgeladen …</p>}
          </div>
        </div>
        <div className="mt-5 flex justify-end gap-3">
          <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg border border-fp-cyan/30 text-sm text-fp-silver">Abbrechen</button>
          <button type="button" onClick={submit} disabled={busy || uploading} className="px-4 py-2 rounded-lg bg-fp-amber text-sm font-medium text-fp-dark hover:bg-fp-cyan disabled:opacity-50">{submitLabel}</button>
        </div>
      </div>
    </div>
  )
}

function Photos({ photos }) {
  const [big, setBig] = useState(null)
  if (!photos?.length) return null
  return (
    <>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {photos.map(p => (
          <button key={p.url} type="button" onClick={() => setBig(p.url)} className="relative">
            <img {...imgProps(p.url, SIZES.thumb)} alt="Foto vom Schaden" className="h-16 w-16 rounded object-cover border border-fp-cyan/20 hover:border-fp-cyan" />
            <span className="absolute bottom-0 left-0 right-0 bg-fp-dark/70 text-[9px] text-center text-fp-silver">{p.kind === 'overview' ? 'Gesamt' : 'Nah'}</span>
          </button>
        ))}
      </div>
      {big && (
        <div className="fixed inset-0 z-[70] bg-black/90 flex items-center justify-center p-4" onClick={() => setBig(null)}>
          <img {...imgProps(big, '100vw', { lazy: false })} alt="Foto vom Schaden (groß)" className="max-h-full max-w-full rounded" />
        </div>
      )}
    </>
  )
}

// Ein Eintrag. actions: JSX mit Knöpfen (je nach Rolle)
function DamageItem({ d, actions, contextNote }) {
  return (
    <li className="rounded-lg border border-fp-silver/15 bg-fp-dark p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-fp-silver">{d.title}</span>
        <span className={`rounded-full border px-2 py-0.5 text-[11px] ${SEVERITY_TONE[d.severity] || ''}`}>{d.severity_text}</span>
        <span className="rounded-full border border-fp-silver/20 px-2 py-0.5 text-[11px] text-fp-silver/60">{d.kind_text}</span>
        {d.status !== 'active' && <span className={`text-[11px] ${STATUS_TONE[d.status]}`}>· {d.status_text}</span>}
      </div>
      {(d.part || d.unit) && <p className="mt-0.5 text-xs text-fp-silver/60">{[d.part, d.unit && `Stück: ${d.unit}`].filter(Boolean).join(' · ')}</p>}
      {d.usage_note && <p className="mt-1 text-xs text-fp-amber">⚠ {d.usage_note}</p>}
      {d.description && <p className="mt-1 text-xs text-fp-silver/70 whitespace-pre-line">{d.description}</p>}
      <Photos photos={d.photos} />
      <p className="mt-1.5 text-[11px] text-fp-silver/55">Dokumentiert am {day(d.created_at)} · {d.source_text}{contextNote ? ` · ${contextNote}` : ''}</p>
      {d.status === 'repaired' && (
        <p className="mt-1 text-[11px] text-green-400">Behoben am {day(d.repaired_at)}{d.repaired_note ? `: ${d.repaired_note}` : ''}</p>
      )}
      {actions && <div className="mt-2 flex flex-wrap gap-2">{actions}</div>}
    </li>
  )
}

const btn = 'inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-xs'
const DISPUTE_ASK = {
  title: 'Meldung bestreiten', text: 'Warum stimmt die Meldung nicht? Das geht an die Moderation. Die Mieter:in bekommt Bescheid.',
  input: { placeholder: 'z. B. Beim Verleih war das Display unbeschädigt (Foto vom …)', minLength: 10 }, confirmLabel: 'Bestreiten', cancelLabel: 'Abbrechen',
}

// Bei der Anzeige
export function DamageList({ equipmentId, canManage = false, quantity = 1 }) {
  const apiUrl = useContext(ApiUrlContext)
  const [dialog, ask] = useConfirm()
  const [data, setData] = useState(null)
  const [form, setForm] = useState(null)   // {mode: 'new'|'edit', damage}
  const [showRepaired, setShowRepaired] = useState(false)
  const load = useCallback(() => {
    fetch(`${apiUrl}equipment/${equipmentId}/damages`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null)).then(d => d && setData(d)).catch(() => {})
  }, [apiUrl, equipmentId])
  useEffect(() => { if (equipmentId) load() }, [equipmentId, load])

  if (!data) return null
  const open = [...(data.pending || []), ...(data.disputed || []), ...(data.active || [])]
  const repaired = data.repaired || []
  if (!canManage && open.length === 0 && repaired.length === 0) return null

  const act = async (d, body, success) => {
    try {
      await send(apiUrl, `equipment/${equipmentId}/damages/${d.id}`, 'PATCH', body)
      toast.success(success)
      load()
    } catch (err) { toast.error(err.message, { autoClose: 5000 }) }
  }
  const repair = async (d) => {
    const ok = await ask({
      title: 'Wirklich als behoben markieren?',
      text: `„${d.title}“ steht dann nicht mehr bei den bekannten Schäden. Im Verlauf bleibt der Eintrag sichtbar (mit Datum). Markiere ihn nur, wenn der Schaden wirklich repariert ist.`,
      confirmLabel: 'Ja, ist behoben', cancelLabel: 'Abbrechen',
    })
    if (!ok) return
    const note = await ask({ title: 'Was wurde gemacht?', text: 'Freiwillig, z. B. „Display getauscht“. Steht im Verlauf.', input: { placeholder: 'Reparatur …', maxLength: 300 }, confirmLabel: 'Speichern', cancelLabel: 'Ohne Notiz' })
    act(d, { action: 'repair', note: note || '' }, 'Als behoben markiert')
  }
  const dispute = async (d) => {
    const text = await ask(DISPUTE_ASK)
    if (text) act(d, { action: 'dispute', text }, 'Bestritten – die Moderation prüft das')
  }
  const remove = async (d) => {
    const ok = await ask({ title: 'Eintrag löschen?', text: 'Löschen geht nur kurz nach dem Anlegen (z. B. bei einem Tippfehler).', confirmLabel: 'Löschen', cancelLabel: 'Abbrechen' })
    if (!ok) return
    try { await send(apiUrl, `equipment/${equipmentId}/damages/${d.id}`, 'DELETE'); toast.success('Gelöscht'); load() } catch (err) { toast.error(err.message, { autoClose: 5000 }) }
  }
  const locked = data.in_active_rental

  const ownerActions = (d) => {
    if (!canManage) return null
    const fresh = d.deletable_until && new Date(d.deletable_until) > new Date() && d.source !== 'handover'
    return (
      <>
        {(d.status === 'pending' || d.status === 'disputed') && (
          <button type="button" className={`${btn} border-green-500/40 text-green-400`} onClick={() => act(d, { action: 'confirm' }, 'Bestätigt')}><CheckCircle2 className="w-3.5 h-3.5" /> Stimmt, bestätigen</button>
        )}
        {d.status === 'pending' && <button type="button" className={`${btn} border-fp-magenta/40 text-fp-magenta-50`} onClick={() => dispute(d)}>Bestreiten</button>}
        {d.status === 'active' && !locked && (
          <>
            <button type="button" className={`${btn} border-fp-cyan/30 text-fp-cyan`} onClick={() => setForm({ mode: 'edit', damage: d })}>Aktualisieren</button>
            <button type="button" className={`${btn} border-green-500/40 text-green-400`} onClick={() => repair(d)}><Wrench className="w-3.5 h-3.5" /> Als behoben markieren</button>
          </>
        )}
        {fresh && <button type="button" className={`${btn} border-fp-silver/30 text-fp-silver/60`} onClick={() => remove(d)}><Trash2 className="w-3.5 h-3.5" /> Löschen</button>}
      </>
    )
  }

  const save = async (values) => {
    if (form.mode === 'new') await send(apiUrl, `equipment/${equipmentId}/damages`, 'POST', values)
    else await send(apiUrl, `equipment/${equipmentId}/damages/${form.damage.id}`, 'PATCH', { action: 'update', ...values })
    toast.success(form.mode === 'new' ? 'Schaden dokumentiert' : 'Aktualisiert')
    setForm(null)
    load()
  }

  return (
    <div className="mt-6 rounded-lg border border-fp-amber/30 bg-fp-dark-50 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="flex items-center gap-2 font-semibold text-fp-silver">
          <AlertTriangle className="w-4 h-4 text-fp-amber" /> Bekannte Schäden ({open.length})
        </p>
        {canManage && (
          <button type="button" onClick={() => setForm({ mode: 'new' })} className={`${btn} border-fp-amber/40 text-fp-amber hover:bg-fp-amber/10`}>
            <Plus className="w-3.5 h-3.5" /> Schaden dokumentieren
          </button>
        )}
      </div>
      <p className="mt-1 text-xs text-fp-silver/60">
        {open.length
          ? 'Diese Schäden waren schon vor einer Ausleihe bekannt. Sieh sie dir an, bevor du anfragst – bei der Übergabe kannst du weitere Vorschäden melden.'
          : 'Noch nichts dokumentiert. Hat das Gerät Gebrauchsspuren oder Macken? Dokumentiere sie mit Fotos – das schützt dich und die Mieter:innen vor Streit.'}
      </p>
      {canManage && locked && <p className="mt-1 text-xs text-fp-amber">Gerade verliehen: Einträge kannst du erst nach der Rückgabe ändern oder als behoben markieren.</p>}
      {open.length > 0 && <ul className="mt-3 space-y-2">{open.map(d => <DamageItem key={d.id} d={d} actions={ownerActions(d)} />)}</ul>}
      {repaired.length > 0 && (
        <div className="mt-3">
          <button type="button" onClick={() => setShowRepaired(s => !s)} className="inline-flex items-center gap-1 text-xs text-fp-silver/60 hover:text-fp-cyan">
            {showRepaired ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />} Behobene Schäden ({repaired.length})
          </button>
          {showRepaired && <ul className="mt-2 space-y-2 opacity-80">{repaired.map(d => <DamageItem key={d.id} d={d} />)}</ul>}
        </div>
      )}
      {form && (
        <DamageForm
          title={form.mode === 'new' ? 'Schaden dokumentieren' : 'Eintrag aktualisieren'}
          intro="Datum und Uhrzeit setzt CrewKit automatisch. So ist später klar, dass der Schaden schon vorher da war."
          initial={form.damage}
          showUnit={quantity > 1}
          submitLabel={form.mode === 'new' ? 'Dokumentieren' : 'Speichern'}
          onSubmit={save}
          onClose={() => setForm(null)}
        />
      )}
      {dialog}
    </div>
  )
}

// In der Ausleihe
export function AgreementDamages({ agreementId, side, equipmentId, quantity = 1, onChanged }) {
  const apiUrl = useContext(ApiUrlContext)
  const [dialog, ask] = useConfirm()
  const [data, setData] = useState(null)
  const [reporting, setReporting] = useState(false)
  const load = useCallback(() => {
    fetch(`${apiUrl}rental/agreements/${agreementId}/damages`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null)).then(d => d && setData(d)).catch(() => {})
  }, [apiUrl, agreementId])
  useEffect(() => { if (agreementId) load() }, [agreementId, load])
  if (!data) return null
  const open = [...(data.pending || []), ...(data.disputed || []), ...(data.active || [])]
  if (!open.length && !data.can_report) return null

  const ownerAct = async (d, body, success) => {
    try { await send(apiUrl, `equipment/${equipmentId}/damages/${d.id}`, 'PATCH', body); toast.success(success); load(); onChanged && onChanged() } catch (err) { toast.error(err.message, { autoClose: 5000 }) }
  }
  const report = async (values) => {
    await send(apiUrl, `rental/agreements/${agreementId}/damages`, 'POST', values)
    toast.success('Vorschaden gemeldet – die Anbieter:in bekommt Bescheid')
    setReporting(false)
    load()
  }
  const until = data.report_until ? new Date(data.report_until).toLocaleTimeString('de-DE', { hour: '2-digit', minute: '2-digit' }) : null

  return (
    <div className="mt-4 rounded-lg border border-fp-amber/30 bg-fp-dark p-3 text-sm">
      <p className="flex items-center gap-2 font-semibold text-fp-silver"><AlertTriangle className="w-4 h-4 text-fp-amber" /> Bekannte Schäden an diesem Gerät ({open.length})</p>
      <p className="mt-1 text-xs text-fp-silver/60">
        Was hier vor der Übergabe steht, war schon vorher da – dafür bist du nicht verantwortlich.
        {side === 'user' && data.can_report && <> Siehst du bei der Übergabe noch etwas? Melde es {until ? `bis ${until} Uhr` : 'vor oder direkt nach der Übergabe'} mit Fotos.</>}
      </p>
      {open.length > 0 && (
        <ul className="mt-2 space-y-2">
          {open.map(d => (
            <DamageItem key={d.id} d={d}
              contextNote={d.before_handover ? 'vor der Übergabe bekannt' : 'nach der Übergabe eingetragen'}
              actions={side === 'owner' && d.status === 'pending' ? (
                <>
                  <button type="button" className={`${btn} border-green-500/40 text-green-400`} onClick={() => ownerAct(d, { action: 'confirm' }, 'Bestätigt')}><CheckCircle2 className="w-3.5 h-3.5" /> Stimmt, bestätigen</button>
                  <button type="button" className={`${btn} border-fp-magenta/40 text-fp-magenta-50`} onClick={async () => {
                    const text = await ask(DISPUTE_ASK)
                    if (text) ownerAct(d, { action: 'dispute', text }, 'Bestritten – die Moderation prüft das')
                  }}>Bestreiten</button>
                </>
              ) : null} />
          ))}
        </ul>
      )}
      {side === 'user' && data.can_report && (
        <button type="button" onClick={() => setReporting(true)} className={`${btn} mt-3 border-fp-amber/40 text-fp-amber hover:bg-fp-amber/10`}>
          <Camera className="w-3.5 h-3.5" /> Vorschaden melden
        </button>
      )}
      {reporting && (
        <DamageForm title="Vorschaden melden"
          intro="Wie bei MILES: Melde Schäden, die du bei der Übergabe siehst, mit einer Nahaufnahme und einer Gesamtansicht. Datum und Uhrzeit setzt CrewKit. Die Anbieter:in bestätigt oder bestreitet."
          showUnit={quantity > 1} submitLabel="Melden" onSubmit={report} onClose={() => setReporting(false)} />
      )}
      {dialog}
    </div>
  )
}

// Beim Einstellen: Einträge sammeln, nach dem Speichern der Anzeige hochladen (postDraftDamages)
// bring = „Ich bringe es selbst mit“ (28.11.2026): keine Rückgabe, also geht es nur darum, was funktioniert.
export function DraftDamages({ value, onChange, quantity = 1, bring = false }) {
  const [form, setForm] = useState(false)
  const list = value || []
  return (
    <div className="rounded-lg border border-fp-amber/30 bg-fp-amber/5 p-4">
      <p className="flex items-center gap-2 font-semibold text-fp-silver"><AlertTriangle className="w-4 h-4 text-fp-amber" /> {bring ? 'Macken und Einschränkungen (empfohlen)' : 'Vorhandene Schäden dokumentieren (empfohlen)'}</p>
      <p className="mt-1 text-xs text-fp-silver/60">
        {bring
          ? 'Was geht nicht oder nur eingeschränkt? Steht bei der Anzeige, das Team plant damit.'
          : 'Kratzer, Dellen, Macken mit Fotos. Sie stehen bei der Anzeige und in jeder Ausleihe – bei der Rückgabe ist klar, was schon da war.'}
      </p>
      {list.length > 0 && (
        <ul className="mt-2 space-y-1">
          {list.map((d, i) => (
            <li key={`${d.title}-${i}`} className="flex items-center justify-between gap-2 rounded border border-fp-silver/15 px-2 py-1 text-sm text-fp-silver">
              <span>{d.title} <span className="text-xs text-fp-silver/60">· {SEVERITY.find(s => s[0] === d.severity)?.[1]} · {d.photos.length} Foto(s)</span></span>
              <button type="button" onClick={() => onChange(list.filter((_, j) => j !== i))} className="text-fp-silver/60 hover:text-fp-magenta-50" aria-label="Entfernen"><X className="w-4 h-4" /></button>
            </li>
          ))}
        </ul>
      )}
      <button type="button" onClick={() => setForm(true)} className={`${btn} mt-3 border-fp-amber/40 text-fp-amber hover:bg-fp-amber/10`}><Plus className="w-3.5 h-3.5" /> Schaden hinzufügen</button>
      {form && (
        <DamageForm title="Schaden dokumentieren" showUnit={quantity > 1} submitLabel="Hinzufügen"
          intro="Wird zusammen mit der Anzeige gespeichert. Datum und Uhrzeit setzt CrewKit."
          onSubmit={async (v) => { onChange([...list, v]); setForm(false) }} onClose={() => setForm(false)} />
      )}
    </div>
  )
}

export async function postDraftDamages(apiUrl, equipmentId, drafts) {
  let failed = 0
  for (const d of drafts || []) {
    try { await send(apiUrl, `equipment/${equipmentId}/damages`, 'POST', d) } catch (err) { failed += 1 }
  }
  return failed
}
