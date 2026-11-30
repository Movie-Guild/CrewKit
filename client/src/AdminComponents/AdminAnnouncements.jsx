import React, { useCallback, useContext, useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { Megaphone } from 'lucide-react'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'
import { AnnouncementItem } from '../components/AnnouncementBar'

// Ankündigungen für alle (2026-10-20, Entscheidung Gründer; server routes/announcements.py): Leiste oben auf jeder Seite,
// endet automatisch nach der gewählten Dauer. Höchstens 3 gleichzeitig. Anlegen und Beenden stehen im Protokoll.
const DAYS = [1, 3, 7, 14, 30]
const STATE_COLOR = { 'läuft': 'text-green-400', geplant: 'text-fp-amber', beendet: 'text-fp-silver/60' }
const input = 'w-full rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-base text-fp-silver outline-none focus:border-fp-cyan'

export default function AdminAnnouncements() {
  const apiUrl = useContext(ApiUrlContext)
  const [rows, setRows] = useState([])
  const [form, setForm] = useState({ text: '', level: 'info', link: '', days: 3 })
  const [busy, setBusy] = useState(false)
  const load = useCallback(async () => {
    const { ok, data } = await apiRequest(apiUrl, 'admin/announcements')
    setRows(ok && Array.isArray(data) ? data : [])
  }, [apiUrl])
  useEffect(() => { load() }, [load])
  const set = (k) => (e) => setForm(f => ({ ...f, [k]: e.target.value }))

  const create = async (e) => {
    e.preventDefault()
    setBusy(true)
    const { ok, data } = await apiRequest(apiUrl, 'admin/announcements', 'POST', { ...form, days: Number(form.days) })
    setBusy(false)
    if (!ok) return toast.error(errorText(data))
    toast.success('Ankündigung ist sichtbar')
    setForm({ text: '', level: 'info', link: '', days: 3 })
    load()
  }
  const end = async (a) => {
    if (!window.confirm(`„${a.text.slice(0, 60)}…“ jetzt beenden?`)) return
    const { ok, data } = await apiRequest(apiUrl, `admin/announcements/${a.id}`, 'PATCH', { action: 'end' })
    if (!ok) return toast.error(errorText(data))
    load()
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="mb-1 flex items-center gap-2 text-xl font-bold text-fp-silver md:text-2xl"><Megaphone className="h-6 w-6 text-fp-cyan" /> Ankündigungen</h2>
        <p className="text-sm text-fp-silver/60">Erscheint oben auf jeder Seite für alle (auch ohne Login), z. B. Wartung oder neue Regeln. Personen können sie wegklicken.</p>
      </div>

      <form onSubmit={create} className="space-y-3 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4">
        <div>
          <label htmlFor="ann-text" className="mb-1 block text-sm text-fp-silver/80">Text ({form.text.length}/300)</label>
          <textarea id="ann-text" rows={2} maxLength={300} value={form.text} onChange={set('text')} className={input}
            placeholder="z. B. Am Sonntag 22–23 Uhr ist CrewKit wegen Wartung nicht erreichbar." />
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label htmlFor="ann-level" className="mb-1 block text-sm text-fp-silver/80">Art</label>
            <select id="ann-level" value={form.level} onChange={set('level')} className={input}>
              <option value="info">Hinweis (blau)</option>
              <option value="warning">Wichtig (rot)</option>
            </select>
          </div>
          <div>
            <label htmlFor="ann-days" className="mb-1 block text-sm text-fp-silver/80">Sichtbar für</label>
            <select id="ann-days" value={form.days} onChange={set('days')} className={input}>
              {DAYS.map(d => <option key={d} value={d}>{d} {d === 1 ? 'Tag' : 'Tage'}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor="ann-link" className="mb-1 block text-sm text-fp-silver/80">Link „Mehr“ (optional)</label>
            <input id="ann-link" value={form.link} onChange={set('link')} className={input} placeholder="/terms/and/conditions oder https://…" />
          </div>
        </div>
        {form.text.trim().length >= 5 && (
          <div>
            <p className="mb-1 text-xs text-fp-silver/60">Vorschau</p>
            <AnnouncementItem a={{ id: 0, text: form.text, level: form.level, link: form.link.trim() || null }} />
          </div>
        )}
        <button type="submit" disabled={busy || form.text.trim().length < 5}
          className="rounded-lg bg-fp-amber px-4 py-2 text-sm font-semibold text-fp-dark hover:bg-fp-cyan disabled:opacity-60">Veröffentlichen</button>
      </form>

      <div>
        <h3 className="mb-2 text-sm font-semibold text-fp-silver">Bisher</h3>
        <ul className="divide-y divide-fp-cyan/10 rounded-lg border border-fp-cyan/20">
          {rows.length === 0 && <li className="p-4 text-sm text-fp-silver/60">Noch keine Ankündigungen.</li>}
          {rows.map(a => (
            <li key={a.id} className="flex flex-wrap items-start gap-3 bg-fp-dark-50 px-3 py-2.5">
              <div className="min-w-0 flex-1">
                <p className="break-words text-sm text-fp-silver">{a.text}</p>
                <p className="text-xs text-fp-silver/60">
                  <span className={STATE_COLOR[a.state]}>{a.state}</span> · {a.level === 'warning' ? 'Wichtig' : 'Hinweis'} ·{' '}
                  {new Date(a.starts_at).toLocaleDateString('de-DE')} – {new Date(a.ended_at || a.ends_at).toLocaleString('de-DE', { day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit' })}
                </p>
              </div>
              {a.state === 'läuft' && <button type="button" onClick={() => end(a)} className="rounded border border-fp-magenta/40 px-2 py-1 text-xs text-fp-magenta-50">Beenden</button>}
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
