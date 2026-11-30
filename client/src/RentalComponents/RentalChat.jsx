import React, { useCallback, useContext, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import { MessageSquare, Send } from 'lucide-react'
import ApiUrlContext from '../Api'
import { MODERATION_TEXT } from '../ReportComponents/ReportContentModal'
import useVisibleInterval from '../utils/useVisibleInterval'
import { getCookie } from '../utils/apiRequest'

// Nachrichten zur Ausleihe (2026-10-06): AUSSCHNITT aus dem einen Chat mit der Person --
// von der Anfrage bis zum Abschluss. Alles bleibt auch im normalen Chat ("Ganzer Chat").
// Schreiben hier = Schreiben in den Chat, mit Link-Karte zu dieser Ausleihe.
// Server: GET/POST /rental/agreements/<id>/messages
const LINK_TARGET = { equipment: (id) => `/equipment/${id}`, project: (id) => `/project/${id}`, agreement: (id) => `/handle/agreements/${id}` }
const time = (v) => {
  const d = new Date(v)
  return isNaN(d) ? '' : d.toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })
}

function RentalChat({ agreementId, otherName, otherProfilePath }) {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)
  const [draft, setDraft] = useState('')
  const [sending, setSending] = useState(false)
  const endRef = useRef(null)

  const load = useCallback(() => {
    if (!agreementId) return
    fetch(`${apiUrl}rental/agreements/${agreementId}/messages`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : null))
      .then(d => { if (d) setData(d) })
      .catch(() => {})
  }, [apiUrl, agreementId])

  useEffect(() => { load() }, [load])
  useVisibleInterval(load, 20000)   // neue Nachrichten ohne Neuladen, nur im sichtbaren Tab

  useEffect(() => { endRef.current?.scrollIntoView({ block: 'nearest' }) }, [data])

  const send = async (e) => {
    e.preventDefault()
    const content = draft.trim()
    if (!content || sending) return
    setSending(true)
    try {
      const r = await fetch(`${apiUrl}rental/agreements/${agreementId}/messages`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRF-TOKEN': getCookie('csrf_access_token') },
        credentials: 'include',
        body: JSON.stringify({ content }),
      })
      const res = await r.json().catch(() => ({}))
      if (!r.ok) { toast.error(res.error || 'Nachricht konnte nicht gesendet werden', { autoClose: 4000 }); return }
      setDraft('')
      load()
    } finally {
      setSending(false)
    }
  }

  const name = otherName || 'die andere Person'
  const items = [
    ...(data?.legacy_comments || []).map(c => ({ ...c, legacy: true })),
    ...(data?.messages || []),
  ].sort((a, b) => new Date(a.created_at) - new Date(b.created_at))

  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center justify-between gap-2 mb-3">
        <h3 className="flex items-center gap-2 font-semibold text-fp-silver">
          <MessageSquare className="w-4 h-4 text-fp-cyan" /> Nachrichten zur Ausleihe
        </h3>
        {data?.thread_id && (
          <Link to={`/inbox?thread=${data.thread_id}`} className="text-xs text-fp-cyan hover:text-fp-amber">Ganzer Chat mit {otherName || 'der Person'} →</Link>
        )}
      </div>
      <p className="text-xs text-fp-silver/60 mb-3">
        Ausschnitt aus deinem Chat mit {otherProfilePath ? <Link to={otherProfilePath} className="text-fp-cyan hover:text-fp-amber underline underline-offset-2">{name}</Link> : name}: von der Anfrage bis zum Abschluss. Alles steht auch im normalen Chat.
      </p>
      <div className="flex-1 space-y-2 max-h-[28rem] overflow-y-auto pr-1">
        {!data && <p className="text-sm text-fp-silver/60">Wird geladen …</p>}
        {data && items.length === 0 && <p className="text-sm text-fp-silver/60">Noch keine Nachrichten. Sprecht hier Übergabe, Rückgabe und Fragen ab.</p>}
        {items.map(m => (
          <div key={`${m.legacy ? 'c' : 'm'}-${m.id}`} className={`flex ${m.mine ? 'justify-end' : 'justify-start'}`}>
            <div className="max-w-[85%]">
              <div className={`rounded-2xl px-3 py-2 text-sm ${m.mine ? 'bg-fp-cyan text-fp-dark rounded-br-md' : 'bg-fp-dark-100 text-fp-silver border border-fp-cyan/20 rounded-bl-md'}`}>
                {m.moderation ? <p className="italic opacity-70">{MODERATION_TEXT[m.moderation]}</p> : <p className="whitespace-pre-wrap break-words">{m.content}</p>}
                {!m.moderation && (m.links || []).filter(l => !(l.kind === 'agreement' && l.id === agreementId)).length > 0 && (
                  <div className="mt-1.5 flex flex-wrap gap-1">
                    {m.links.filter(l => !(l.kind === 'agreement' && l.id === agreementId)).map(l => (
                      <Link key={`${l.kind}-${l.id}`} to={LINK_TARGET[l.kind]?.(l.id) || '#'}
                        className={`rounded-full px-2 py-0.5 text-[11px] border ${m.mine ? 'border-fp-dark/30 text-fp-dark' : 'border-fp-cyan/30 text-fp-cyan'}`}>{l.label}</Link>
                    ))}
                  </div>
                )}
              </div>
              <p className={`mt-0.5 text-[11px] text-fp-silver/55 ${m.mine ? 'text-right' : ''}`}>{time(m.created_at)}{m.legacy ? ' · früherer Kommentar' : ''}</p>
            </div>
          </div>
        ))}
        <div ref={endRef} />
      </div>
      <form onSubmit={send} className="mt-3 flex gap-2">
        <input aria-label="Nachricht" value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={5000} placeholder={`Nachricht an ${name} …`}
          className="flex-1 rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan" />
        <button type="submit" disabled={sending || !draft.trim()} className="rounded-lg bg-fp-amber px-3 py-2 text-fp-dark hover:bg-fp-cyan disabled:opacity-50" aria-label="Senden">
          <Send className="w-4 h-4" />
        </button>
      </form>
    </div>
  )
}

export default RentalChat
