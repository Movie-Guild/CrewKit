import React, { useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { Megaphone, AlertTriangle, X } from 'lucide-react'
import ApiUrlContext from '../Api'
import { safeHref } from '../utils/links'

// Ankündigungen für alle (2026-10-20, server routes/announcements.py): Leiste oben auf jeder Seite, z. B. Wartung.
// Wegklicken merkt sich nur dieser Browser (localStorage, darf fehlen); neue Ankündigungen erscheinen wieder.
const KEY = 'ck_hidden_announcements'
const readHidden = () => { try { return JSON.parse(localStorage.getItem(KEY) || '[]') } catch { return [] } }

export function AnnouncementItem({ a, onHide }) {
  const warn = a.level === 'warning'
  const Icon = warn ? AlertTriangle : Megaphone
  const internal = a.link && a.link.startsWith('/')
  return (
    <div role="status" className={`flex items-start gap-2 rounded-lg border px-3 py-2 text-xs text-fp-silver md:gap-3 md:px-4 md:py-3 md:text-sm ${warn ? 'border-fp-magenta/50 bg-fp-magenta/10' : 'border-fp-cyan/40 bg-fp-cyan/10'}`}>
      <Icon className={`mt-0.5 h-4 w-4 shrink-0 md:h-5 md:w-5 ${warn ? 'text-fp-magenta-50' : 'text-fp-cyan'}`} />
      <p className="min-w-0 flex-1 break-words">
        {a.text}
        {a.link && (internal
          ? <> <Link to={a.link} className="underline hover:text-fp-amber">Mehr</Link></>
          : <> <a href={safeHref(a.link)} target="_blank" rel="noopener noreferrer" className="underline hover:text-fp-amber">Mehr</a></>)}
      </p>
      {onHide && <button type="button" onClick={() => onHide(a.id)} title="Ausblenden" aria-label="Ankündigung ausblenden" className="text-fp-silver/60 hover:text-fp-silver"><X className="h-4 w-4" /></button>}
    </div>
  )
}

export default function AnnouncementBar() {
  const apiUrl = useContext(ApiUrlContext)
  const [items, setItems] = useState([])
  const [hidden, setHidden] = useState(readHidden)
  useEffect(() => {
    let alive = true
    const load = () => fetch(`${apiUrl}announcements`).then(r => (r.ok ? r.json() : [])).then(d => alive && Array.isArray(d) && setItems(d)).catch(() => {})
    load()
    const t = setInterval(load, 10 * 60 * 1000)
    return () => { alive = false; clearInterval(t) }
  }, [apiUrl])
  const hide = (id) => {
    const next = [...hidden, id].slice(-50)
    setHidden(next)
    try { localStorage.setItem(KEY, JSON.stringify(next)) } catch { /* privater Modus: nur fuer diesen Aufruf */ }
  }
  const shown = items.filter(a => !hidden.includes(a.id))
  if (!shown.length) return null
  return (
    <div className="mx-auto max-w-4xl space-y-2 px-3 pt-2 md:px-4 md:pt-4">
      {shown.map(a => <AnnouncementItem key={a.id} a={a} onHide={hide} />)}
    </div>
  )
}
