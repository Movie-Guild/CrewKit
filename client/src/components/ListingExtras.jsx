import React, { useCallback, useContext, useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { BadgeCheck, CalendarSync, Copy, ExternalLink, Package, Wrench, X, Zap, Users } from 'lucide-react'
import ApiUrlContext from '../Api'
import { useConfirm } from './ConfirmDialog'
import { getCookie } from '../utils/apiRequest'

// Kleine Bausteine für Anzeigen und Profile (2026-10-06): Ausweis-Abzeichen, Sofort buchen, Set-Inhalt,
// Wartungs-Heft, Kalender-Abgleich, Drehgenehmigung-Hilfe, Einladen, Ausweis-Prüfung (Moderation).
async function call(apiUrl, url, method = 'POST', body) {
  const r = await fetch(`${apiUrl}${url}`, {
    method, credentials: 'include',
    headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
    body: body ? JSON.stringify(body) : undefined,
  })
  const data = r.status === 204 ? {} : await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.error || 'Hat nicht geklappt')
  return data
}
const field = 'rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan'

export function VerifiedBadge({ verification, className = '' }) {
  if (!verification?.verified) return null
  return (
    <span title={`${verification.method_text} – gültig bis ${new Date(verification.until).toLocaleDateString('de-DE')}`}
      className={`inline-flex items-center gap-1 rounded-full border border-green-500/40 bg-green-500/10 px-2 py-0.5 text-xs text-green-400 ${className}`}>
      <BadgeCheck className="w-3.5 h-3.5" /> Ausweis geprüft
    </span>
  )
}

export function InstantBadge({ on }) {
  if (!on) return null
  return (
    <span title="Geprüfte, zuverlässige Mitglieder werden sofort angenommen" className="inline-flex items-center gap-1 rounded-full border border-fp-amber/40 bg-fp-amber/10 px-2 py-0.5 text-xs text-fp-amber">
      <Zap className="w-3.5 h-3.5" /> Sofort buchen
    </span>
  )
}

export const parseKit = (raw) => {
  if (!raw) return []
  if (Array.isArray(raw)) return raw
  try { return JSON.parse(raw) || [] } catch (e) { return [] }
}

export function KitContentsView({ raw }) {
  const kit = parseKit(raw)
  if (!kit.length) return null
  return (
    <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4">
      <p className="flex items-center gap-2 font-semibold text-fp-silver"><Package className="w-4 h-4 text-fp-cyan" /> Im Set enthalten</p>
      <ul className="mt-2 grid grid-cols-1 sm:grid-cols-2 gap-1 text-sm text-fp-silver/80">
        {kit.map((k, i) => <li key={i}>{k.qty}× {k.name}</li>)}
      </ul>
      <p className="mt-2 text-xs text-fp-silver/60">Alles zusammen ist eine Ausleihe.</p>
    </div>
  )
}

// Editor: eine Zeile pro Teil, z. B. "2 Akku" oder "2× Akku"
export const kitToText = (raw) => parseKit(raw).map(k => `${k.qty}× ${k.name}`).join('\n')
export const textToKit = (text) => (text || '').split('\n').map(l => l.trim()).filter(Boolean).map(l => {
  const m = l.match(/^(\d+)\s*[x×]?\s+(.+)$/i)
  return m ? { qty: Number(m[1]), name: m[2] } : { qty: 1, name: l }
})
export function KitContentsEditor({ value, onChange }) {
  return (
    <label className="block text-sm text-fp-silver">Set-Inhalt (freiwillig) – ein Teil pro Zeile
      <textarea rows={4} value={value} onChange={(e) => onChange(e.target.value)} placeholder={'1× Sony FX3\n2× Akku NP-FZ100\n1× Käfig + Top-Handle'}
        className={`mt-1 w-full ${field}`} />
      <span className="text-xs text-fp-silver/60">Mehrere Teile als ein Set anbieten: Mieter:innen fragen alles mit einer Anfrage an.</span>
    </label>
  )
}

export function ServiceLog({ equipmentId, canManage }) {
  const apiUrl = useContext(ApiUrlContext)
  const [rows, setRows] = useState(null)
  const [title, setTitle] = useState('')
  const [dialog, ask] = useConfirm()
  const load = useCallback(() => {
    fetch(`${apiUrl}equipment/${equipmentId}/service`, { credentials: 'include' }).then(r => (r.ok ? r.json() : [])).then(setRows).catch(() => setRows([]))
  }, [apiUrl, equipmentId])
  useEffect(() => { load() }, [load])
  if (!rows || (!rows.length && !canManage)) return null
  const add = async () => {
    try { await call(apiUrl, `equipment/${equipmentId}/service`, 'POST', { title }); setTitle(''); load() } catch (err) { toast.error(err.message) }
  }
  // Eintrag löschen (2026-10-28, B14): der Server konnte es schon, die Oberfläche bot es nicht an
  const remove = async (row) => {
    if (!await ask({ title: 'Eintrag löschen?', text: row.title, confirmLabel: 'Löschen', cancelLabel: 'Abbrechen' })) return
    try { await call(apiUrl, `equipment/${equipmentId}/service/${row.id}`, 'DELETE'); load() } catch (err) { toast.error(err.message) }
  }
  return (
    <div className="mt-4 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4">
      <p className="flex items-center gap-2 font-semibold text-fp-silver"><Wrench className="w-4 h-4 text-fp-cyan" /> Wartungs-Heft</p>
      {rows.length > 0 && (
        <ul className="mt-2 space-y-1 text-sm text-fp-silver/80">
          {rows.slice(0, 8).map(r => (
            <li key={r.id} className="flex items-start gap-2">
              <span className="min-w-0 flex-1"><span className="text-fp-silver/60">{new Date(r.done_on).toLocaleDateString('de-DE')}:</span> {r.title}{r.note ? ` – ${r.note}` : ''}</span>
              {canManage && (
                <button type="button" onClick={() => remove(r)} aria-label={`Eintrag „${r.title}“ löschen`}
                  className="-m-1 shrink-0 p-2 text-fp-silver/55 hover:text-fp-silver"><X className="w-4 h-4" /></button>
              )}
            </li>
          ))}
        </ul>
      )}
      {canManage && (
        <div className="mt-2 flex gap-2">
          <input aria-label="Neuer Eintrag im Wartungs-Heft" value={title} onChange={(e) => setTitle(e.target.value)} maxLength={120} placeholder="z. B. Sensor gereinigt, Firmware aktualisiert" className={`flex-1 ${field}`} />
          <button type="button" onClick={add} disabled={title.trim().length < 3} className="rounded-lg bg-fp-amber px-3 py-2 text-sm font-medium text-fp-dark disabled:opacity-50">Eintragen</button>
        </div>
      )}
      {dialog}
    </div>
  )
}

export function CalendarSyncBox({ equipmentId }) {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)
  const [url, setUrl] = useState('')
  const load = useCallback(() => {
    fetch(`${apiUrl}equipment/${equipmentId}/calendar`, { credentials: 'include' }).then(r => (r.ok ? r.json() : null)).then(d => { setData(d); setUrl(d?.import_url || '') }).catch(() => {})
  }, [apiUrl, equipmentId])
  useEffect(() => { load() }, [load])
  if (!data) return null
  const base = (apiUrl || '').replace(/\/$/, '')
  const exportUrl = data.export_path ? `${base.startsWith('http') ? base : window.location.origin + base}${data.export_path}` : null
  const act = async (body, ok) => {
    try { const r = await call(apiUrl, `equipment/${equipmentId}/calendar`, 'POST', body); toast.success(ok + (r.imported_days !== undefined ? ` (${r.imported_days} Tage)` : '')); load() } catch (err) { toast.error(err.message, { autoClose: 5000 }) }
  }
  return (
    <div className="mt-4 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4 text-sm">
      <p className="flex items-center gap-2 font-semibold text-fp-silver"><CalendarSync className="w-4 h-4 text-fp-cyan" /> Kalender-Abgleich (iCal)</p>
      <p className="mt-1 text-xs text-fp-silver/60">Export: gebuchte und gesperrte Tage in deinem Kalender (Google, Apple, Outlook) – ohne Namen. Import: Tage aus einem anderen Kalender werden hier gesperrt (nächtlicher Abgleich).</p>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {exportUrl ? (
          <button type="button" onClick={() => { navigator.clipboard?.writeText(exportUrl); toast.success('Link kopiert – geheim halten') }}
            className="inline-flex items-center gap-1 rounded-lg border border-fp-cyan/30 px-2.5 py-1 text-xs text-fp-cyan"><Copy className="w-3.5 h-3.5" /> Export-Link kopieren</button>
        ) : null}
        <button type="button" onClick={() => act({ action: 'new_token' }, exportUrl ? 'Neuer Link (alter gilt nicht mehr)' : 'Export-Link erstellt')}
          className="rounded-lg border border-fp-silver/30 px-2.5 py-1 text-xs text-fp-silver/70">{exportUrl ? 'Link erneuern' : 'Export-Link erstellen'}</button>
      </div>
      <label htmlFor={`ical-import-${equipmentId}`} className="mt-3 block text-xs text-fp-silver/70">Import: iCal-Link eines anderen Kalenders</label>
      <div className="mt-1 flex flex-wrap gap-2">
        <input id={`ical-import-${equipmentId}`} value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://…" className={`flex-1 min-w-[12rem] ${field}`} />
        <button type="button" onClick={() => act({ action: 'set_import', url }, 'Importiert')} className="rounded-lg bg-fp-amber px-3 py-2 text-xs font-medium text-fp-dark">Importieren</button>
        {data.import_url && <button type="button" onClick={() => act({ action: 'remove_import' }, 'Import entfernt')} className="rounded-lg border border-fp-silver/30 px-2.5 py-1 text-xs text-fp-silver/60">Entfernen</button>}
      </div>
      {data.synced_at && <p className="mt-1 text-[11px] text-fp-silver/55">Zuletzt abgeglichen: {new Date(data.synced_at).toLocaleString('de-DE')}</p>}
    </div>
  )
}

// Zuständige Stellen für Drehgenehmigungen (offizielle Seiten, Stand 2026-10)
const PERMIT_LINKS = {
  'Berlin': ['Berlin Brandenburg Film Commission', 'https://www.bbfc.de/en/service/permits'],
  'Brandenburg': ['Berlin Brandenburg Film Commission', 'https://www.bbfc.de/en/service/permits'],
  'Bayern': ['Stadt München: Drehgenehmigungen', 'https://stadt.muenchen.de/infos/drehgenehmigungen.html'],
  'Baden-Württemberg': ['Film Commission Region Stuttgart', 'https://film.region-stuttgart.de/wp-content/uploads/2025/04/Informationen-zu-Film-und-Drehgenehmigungen-in-Stuttgart.pdf'],
  'Nordrhein-Westfalen': ['Stadt Köln: Drehgenehmigungen', 'https://www.stadt-koeln.de/service/produkt/drehgenehmigungen'],
  'NRW': ['Stadt Köln: Drehgenehmigungen', 'https://www.stadt-koeln.de/service/produkt/drehgenehmigungen'],
}
export function PermitHelp({ state, permit }) {
  const link = PERMIT_LINKS[state]
  if (!permit || permit.startsWith('nicht nötig') || permit === 'liegt vor') return null
  return (
    <p className="mt-2 text-xs text-fp-silver/60">
      Drehgenehmigung nötig? Zuständig ist meist die Stadt bzw. der Eigentümer des Ortes.
      {link && <> Beispiel/Infos: <a href={link[1]} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-0.5 text-fp-cyan hover:text-fp-amber underline underline-offset-2">{link[0]} <ExternalLink className="w-3 h-3" /></a></>}
    </p>
  )
}

export function InviteBox() {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)
  useEffect(() => { fetch(`${apiUrl}my/referral`, { credentials: 'include' }).then(r => (r.ok ? r.json() : null)).then(setData).catch(() => {}) }, [apiUrl])
  if (!data?.path) return null
  const link = `${window.location.origin}${data.path}`
  return (
    <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4 text-sm">
      <p className="flex items-center gap-2 font-semibold text-fp-silver"><Users className="w-4 h-4 text-fp-cyan" /> Leute einladen</p>
      <p className="mt-1 text-xs text-fp-silver/60">Je mehr Leute aus deiner Gegend dabei sind, desto mehr Equipment und Crew findest du. Ab 3 Einladungen gibt es das Abzeichen „Botschafter:in“. Bisher: {data.count}.</p>
      <button type="button" onClick={() => { navigator.clipboard?.writeText(link); toast.success('Einladungs-Link kopiert') }}
        className="mt-2 inline-flex items-center gap-1 rounded-lg border border-fp-cyan/30 px-2.5 py-1 text-xs text-fp-cyan"><Copy className="w-3.5 h-3.5" /> Link kopieren</button>
    </div>
  )
}

// Eigenes Profil: Status der Ausweis-Prüfung + Erklärung
export function IdentityBox() {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)
  useEffect(() => { fetch(`${apiUrl}my/verification`, { credentials: 'include' }).then(r => (r.ok ? r.json() : null)).then(setData).catch(() => {}) }, [apiUrl])
  if (!data) return null
  return (
    <div className="rounded-lg border border-green-500/20 bg-fp-dark-50 p-4 text-sm">
      <p className="flex items-center gap-2 font-semibold text-fp-silver"><BadgeCheck className="w-4 h-4 text-green-400" /> Ausweis-Prüfung</p>
      {data.verified
        ? <p className="mt-1 text-fp-silver/80">Geprüft ({data.method_text}) – gültig bis {new Date(data.until).toLocaleDateString('de-DE')}.</p>
        : <p className="mt-1 text-fp-silver/80">Noch nicht geprüft. Mit Prüfung bekommst du das Abzeichen „Ausweis geprüft“ und kannst „Sofort buchen“ nutzen.</p>}
      <p className="mt-1 text-xs text-fp-silver/60">
        Datensparsam: CrewKit speichert nur das Ergebnis, nie Ausweis-Bilder oder -Nummern. Gültig bis zum Ablauf deines Ausweises, höchstens {data.valid_years} Jahre.
        Jetzt möglich: {data.available_methods.map(m => m.text).join(', ')} (z. B. bei einer Partner-Hochschule). Geplant: {data.planned_methods.map(m => m.text).join(', ')}.
      </p>
    </div>
  )
}

// Moderation: Ausweis vor Ort geprüft
export function AdminVerifyButton({ person, onDone }) {
  const apiUrl = useContext(ApiUrlContext)
  const [dialog, ask] = useConfirm()
  const run = async () => {
    const until = await ask({ title: 'Ausweis vor Ort geprüft', text: 'Gültig bis (Datum auf dem Ausweis, JJJJ-MM-TT). Keine Kopie, keine Nummer speichern.', input: { placeholder: '2031-05-01', minLength: 10 }, confirmLabel: 'Weiter', cancelLabel: 'Abbrechen' })
    if (!until) return
    const birth = await ask({ title: 'Geburtsdatum (für Altersregeln)', text: 'JJJJ-MM-TT – leer lassen, wenn nicht nötig.', input: { placeholder: '2000-01-31' }, confirmLabel: 'Speichern', cancelLabel: 'Ohne' })
    try {
      await call(apiUrl, 'admin/verification', 'POST', { person, method: 'in_person', document_valid_until: until, birth_date: birth || undefined })
      toast.success('Als geprüft gespeichert')
      onDone && onDone()
    } catch (err) { toast.error(err.message, { autoClose: 5000 }) }
  }
  return (
    <>
      <button type="button" onClick={run} className="inline-flex items-center gap-1 rounded-lg border border-green-500/40 px-2.5 py-1 text-xs text-green-400"><BadgeCheck className="w-3.5 h-3.5" /> Ausweis vor Ort geprüft</button>
      {dialog}
    </>
  )
}
