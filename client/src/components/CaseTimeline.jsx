import React, { useCallback, useContext, useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { Lock, MessageSquare, HelpCircle, UserCheck, UserX, Send } from 'lucide-react'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'

// Fall-Verlauf (2026-10-20, server core/cases.py). Vorbild Zendesk (interne Notiz vs. Antwort an Beteiligte, Übernehmen,
// Textbausteine), GitHub (ein Verlauf je Fall). Admin-Ansicht: CaseTimeline. Beteiligte: CaseThread (unten).

const TEMPLATES = {
  org_application: [
    'Bitte schick uns eine kurze Mail von deiner dienstlichen Adresse, damit wir sie bestätigen können.',
    'Bitte ergänze die Website der Institution oder einen Link, der eure Einrichtung zeigt.',
    'Wer entscheidet bei euch über den Verleih (Name und Funktion)?',
  ],
  org_license: [
    'Wie viele Mitglieder und Geräte erwartet ihr in den nächsten 6 Monaten?',
    'Bitte bestätigt zuerst eure E-Mail-Domain im Bereich der Institution.',
    'Wofür braucht ihr mehr als die kostenlose Stufe (z. B. Semesterstart, neues Medienlabor)?',
  ],
  community_request: [
    'Bitte nenn eine offizielle Quelle (Stadt oder Betreiber), die das Drehen ohne Genehmigung erlaubt.',
    'Ist der Ort frei zugänglich – ohne Eintritt, Hausrecht oder Anmeldung?',
  ],
  damage_claim: [
    'Bitte ladet Fotos vom Zustand bei Übergabe und Rückgabe hoch (Zustandsbericht in der Ausleihe).',
    'Habt ihr schon direkt miteinander gesprochen? Eine Einigung bestätigt ihr hier mit „Wir haben uns geeinigt“.',
    'Bitte nennt die Höhe und einen Nachweis (Rechnung oder Kostenvoranschlag).',
  ],
  report: ['Geprüft, kein Handlungsbedarf.', 'Person verwarnt.', 'Weitere Meldungen abwarten.'],
  feedback: ['An die Entwicklung weitergegeben.', 'Ist behoben.', 'Idee notiert.', 'Beantwortet.',
    'Widerspruch geprüft: Entscheidung bleibt (Begründung an die Person geschickt).', 'Widerspruch berechtigt: Maßnahme zurückgenommen.'],
}

const fmt = (iso) => (iso ? new Date(iso).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' }) : '')

function NoteRow({ note, admin }) {
  const internal = note.visibility === 'internal'
  const system = note.author_type === 'system'
  const mod = note.author_type === 'admin'
  return (
    <li className={`rounded-lg border px-3 py-2 text-sm ${system ? 'border-transparent bg-transparent text-fp-silver/60' : internal ? 'border-fp-amber/30 bg-fp-amber/5' : mod ? 'border-fp-cyan/30 bg-fp-cyan/5' : 'border-fp-silver/20 bg-fp-dark-100'}`}>
      <div className="flex flex-wrap items-center gap-2 text-xs text-fp-silver/60">
        <span className="font-medium text-fp-silver/80">{admin && note.admin_name ? `${note.admin_name} (Moderation)` : note.author}</span>
        {admin && internal && !system && <span className="inline-flex items-center gap-1 rounded bg-fp-amber/20 px-1.5 text-fp-amber"><Lock className="h-3 w-3" /> intern</span>}
        <span className="ml-auto">{fmt(note.created_at)}</span>
      </div>
      <p className={`mt-0.5 whitespace-pre-line ${system ? 'italic' : 'text-fp-silver'}`}>{note.body}</p>
    </li>
  )
}

export function CaseTimeline({ caseType, caseId, onChanged, compact = false }) {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)
  const [body, setBody] = useState('')
  const [mode, setMode] = useState('internal')   // internal | message | ask
  const [busy, setBusy] = useState(false)
  const [assigning, setAssigning] = useState(false)

  const load = useCallback(async () => {
    const { ok, data: d } = await apiRequest(apiUrl, `admin/cases/${caseType}/${caseId}`)
    if (ok) setData(d)
  }, [apiUrl, caseType, caseId])
  useEffect(() => { load() }, [load])

  const send = async (e) => {
    e.preventDefault()
    if (!body.trim()) return
    setBusy(true)
    const payload = { body, visibility: mode === 'internal' ? 'internal' : 'parties', ask: mode === 'ask' }
    const { ok, data: d } = await apiRequest(apiUrl, `admin/cases/${caseType}/${caseId}/notes`, 'POST', payload)
    setBusy(false)
    if (!ok) return toast.error(errorText(d))
    setData(prev => ({ ...prev, ...d }))
    setBody('')
    toast.success(mode === 'internal' ? 'Notiz gespeichert' : mode === 'ask' ? 'Rückfrage gesendet' : 'Nachricht gesendet')
    onChanged && onChanged()
  }

  const assign = async (action) => {
    setAssigning(true)
    const { ok, data: d } = await apiRequest(apiUrl, `admin/cases/${caseType}/${caseId}/assign`, 'POST', { action })
    setAssigning(false)
    if (!ok) { toast.error(errorText(d)); return load() }
    load()
    onChanged && onChanged()
  }

  if (!data) return <p className="text-xs text-fp-silver/55">Verlauf lädt…</p>
  const canParties = data.parties_can_answer
  const modes = [['internal', 'Interne Notiz', Lock], ...(canParties ? [['message', 'Nachricht an Beteiligte', MessageSquare], ['ask', 'Rückfrage (wartet auf Antwort)', HelpCircle]] : [])]
  return (
    <div className="rounded-lg border border-fp-cyan/10 bg-fp-dark p-3">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-fp-silver/60">Verlauf</h2>
        {data.waiting_on === 'parties' && <span className="rounded bg-fp-amber/20 px-1.5 py-0.5 text-[11px] text-fp-amber">wartet auf Antwort</span>}
        <span className="ml-auto text-xs text-fp-silver/60">{data.assigned_to_me ? 'Du bist zuständig' : data.assigned_admin_name ? `Zuständig: ${data.assigned_admin_name}` : 'Niemand zuständig'}</span>
        {/* Wer zuständig ist, sieht nur „Abgeben“; bei fremder Zuständigkeit heißt Übernehmen „Vertretung“ (F47) */}
        {!data.assigned_to_me && <button type="button" disabled={assigning} onClick={() => assign('take')} className="inline-flex items-center gap-1 rounded border border-fp-cyan/30 px-2 py-0.5 text-xs text-fp-cyan hover:bg-fp-cyan/10 disabled:opacity-40"><UserCheck className="h-3.5 w-3.5" /> {data.assigned_admin_id ? 'Übernehmen (Vertretung)' : 'Übernehmen'}</button>}
        {data.can_release && <button type="button" disabled={assigning} onClick={() => assign('release')} className="inline-flex items-center gap-1 rounded border border-fp-silver/20 px-2 py-0.5 text-xs text-fp-silver/60 disabled:opacity-40"><UserX className="h-3.5 w-3.5" /> Abgeben</button>}
      </div>
      {data.notes.length === 0 ? <p className="text-xs text-fp-silver/55">Noch keine Einträge.</p> : (
        <ul className={`space-y-1.5 ${compact ? 'max-h-64 overflow-y-auto' : ''}`}>{data.notes.map(n => <NoteRow key={n.id} note={n} admin />)}</ul>
      )}
      <form onSubmit={send} className="mt-3 space-y-2">
        <div className="flex flex-wrap gap-1.5">
          {modes.map(([key, label, Icon]) => (
            <button key={key} type="button" onClick={() => setMode(key)}
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs ${mode === key ? 'border-fp-cyan bg-fp-cyan/15 text-fp-cyan' : 'border-fp-silver/20 text-fp-silver/60'}`}>
              <Icon className="h-3.5 w-3.5" /> {label}
            </button>
          ))}
        </div>
        {(TEMPLATES[caseType] || []).length > 0 && (
          <select aria-label="Textbaustein einfügen" value="" onChange={(e) => e.target.value && setBody(b => (b ? `${b}\n${e.target.value}` : e.target.value))}
            className="w-full rounded-lg border border-fp-cyan/20 bg-fp-dark-100 px-2 py-1.5 text-xs text-fp-silver/80">
            <option value="">Textbaustein einfügen …</option>
            {TEMPLATES[caseType].map(t => <option key={t} value={t}>{t}</option>)}
          </select>
        )}
        <textarea aria-label="Nachricht" value={body} onChange={(e) => setBody(e.target.value)} rows={2} maxLength={2000}
          placeholder={mode === 'internal' ? 'Nur für Admins sichtbar …' : 'Geht als Glocke an die Beteiligten …'}
          className="w-full rounded-lg border border-fp-cyan/20 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan" />
        <button type="submit" disabled={busy || !body.trim()}
          className="inline-flex items-center gap-1.5 rounded-lg bg-fp-cyan px-3 py-1.5 text-xs font-semibold text-fp-dark hover:bg-fp-amber disabled:opacity-40">
          <Send className="h-3.5 w-3.5" /> {mode === 'internal' ? 'Notiz speichern' : mode === 'ask' ? 'Rückfrage senden' : 'Nachricht senden'}
        </button>
      </form>
    </div>
  )
}

// Beteiligte: Verlauf ihres Falls (nur Nachrichten an sie + ihre Antworten) und Antworten
// headingLevel: passend zur Seite (Institution: 3 unter den Karten-Titeln h2, sonst wie bisher 4)
export function CaseThread({ caseType, caseId, title = 'Verlauf mit der Moderation', emptyText = 'Noch keine Nachrichten.', className = '', headingLevel = 4 }) {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)
  const [body, setBody] = useState('')
  const [busy, setBusy] = useState(false)
  const load = useCallback(async () => {
    const { ok, data: d } = await apiRequest(apiUrl, `cases/${caseType}/${caseId}/notes`)
    if (ok) setData(d)
  }, [apiUrl, caseType, caseId])
  useEffect(() => { load() }, [load])
  const send = async (e) => {
    e.preventDefault()
    if (!body.trim()) return
    setBusy(true)
    const { ok, data: d } = await apiRequest(apiUrl, `cases/${caseType}/${caseId}/notes`, 'POST', { body })
    setBusy(false)
    if (!ok) return toast.error(errorText(d))
    setData(d)
    setBody('')
    toast.success('Gesendet')
  }
  if (!data) return null
  const Heading = `h${headingLevel}`
  return (
    <div className={`rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-3 ${className}`}>
      <Heading className="mb-2 text-sm font-semibold text-fp-silver">{title}</Heading>
      {data.waiting_on_you && <p className="mb-2 rounded bg-fp-amber/15 px-2 py-1 text-xs text-fp-amber">Die Moderation wartet auf deine Antwort.</p>}
      {data.notes.length === 0 ? <p className="text-xs text-fp-silver/60">{emptyText}</p> : (
        <ul className="space-y-1.5">{data.notes.map(n => <NoteRow key={n.id} note={n} />)}</ul>
      )}
      <form onSubmit={send} className="mt-2 flex items-end gap-2">
        <textarea aria-label="Antwort" value={body} onChange={(e) => setBody(e.target.value)} rows={2} maxLength={2000} placeholder="Antwort schreiben …"
          className="flex-1 rounded-lg border border-fp-cyan/20 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver placeholder-fp-silver/55 outline-none focus:border-fp-cyan" />
        <button type="submit" disabled={busy || !body.trim()} aria-label="Senden"
          className="rounded-lg bg-fp-cyan p-2.5 text-fp-dark hover:bg-fp-amber disabled:opacity-40"><Send className="h-4 w-4" /></button>
      </form>
    </div>
  )
}
