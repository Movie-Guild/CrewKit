import React, { useCallback, useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import { Bell, BellOff, Trash2 } from 'lucide-react'
import ApiUrlContext from '../Api'
import { UserSessionContext } from '../UserComponents/SessionContext'
import { getCookie } from '../utils/apiRequest'
import { PixelBild } from '../design/PixelIcon';

// Gespeicherte Suchen mit Benachrichtigung (2026-10-06, server/core/saved_searches.py).
// kind: 'equipment' | 'studio' | 'location' | 'all' | 'project' | 'person'
async function call(apiUrl, url, method, body) {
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

export function SaveSearchButton({ kind, filters, className = '' }) {
  const apiUrl = useContext(ApiUrlContext)
  const { currentUser } = UserSessionContext()
  const [busy, setBusy] = useState(false)
  if (!currentUser) return null
  const clean = Object.fromEntries(Object.entries(filters || {}).filter(([, v]) => v !== '' && v !== null && v !== undefined && v !== false))
  const save = async () => {
    setBusy(true)
    try {
      const s = await call(apiUrl, 'my/saved-searches', 'POST', { kind, filters: clean })
      toast.success(<span>🔔 Gespeichert: {s.summary}. Du bekommst Bescheid, wenn etwas Neues passt. <Link to="/suchen" className="underline">Meine Suchen</Link></span>, { autoClose: 6000 })
    } catch (err) {
      toast.info(err.message, { autoClose: 4000 })
    } finally {
      setBusy(false)
    }
  }
  return (
    <button type="button" onClick={save} disabled={busy}
      title={Object.keys(clean).length ? 'Mit diesen Filtern benachrichtigen' : 'Ohne Filter: bei allem Neuen dieser Art benachrichtigen'}
      aria-label="Suche speichern"
      className={`inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-fp-amber/40 px-2.5 md:px-3 py-2 text-sm text-fp-amber hover:bg-fp-amber/10 disabled:opacity-50 ${className}`}>
      {/* Handy (2026-10-17): nur die Glocke, Text ab md */}
      <Bell className="w-4 h-4" /> <span className="hidden md:inline">Suche speichern</span>
    </button>
  )
}

const LIST_PATH = { equipment: '/equipment', studio: '/equipment', location: '/locations', all: '/equipment', project: '/projects', person: '/people' }

export function MySavedSearches({ embedded = false }) {
  const apiUrl = useContext(ApiUrlContext)
  const [rows, setRows] = useState(null)
  const load = useCallback(() => {
    fetch(`${apiUrl}my/saved-searches`, { credentials: 'include' }).then(r => (r.ok ? r.json() : [])).then(setRows).catch(() => setRows([]))
  }, [apiUrl])
  useEffect(() => { load() }, [load])
  const toggle = async (s) => { try { await call(apiUrl, `my/saved-searches/${s.id}`, 'PATCH', { notify: !s.notify }); load() } catch (err) { toast.error(err.message) } }
  const remove = async (s) => { try { await call(apiUrl, `my/saved-searches/${s.id}`, 'DELETE'); toast.success('Gelöscht'); load() } catch (err) { toast.error(err.message) } }
  return (
    // embedded: im Dashboard (Titel steht dort schon in der Kopfzeile)
    <section className={embedded ? 'max-w-3xl px-3 py-4 md:px-8 md:py-6' : 'mx-auto max-w-3xl px-4 py-10'}>
      {!embedded && <h1 className="ck-pixelschrift text-2xl font-semibold text-fp-silver">Meine gespeicherten Suchen</h1>}
      <p className="mt-1 text-sm text-fp-silver/60">
        Du bekommst eine Glocke, sobald etwas Neues passt (höchstens 10 pro Suche und Tag). Speichern kannst du auf den Seiten
        Equipment, Studios, Drehorte, Projekte und Personen mit „🔔 Suche speichern“. Ohne Filter heißt: alles Neue dieser Art.
      </p>
      {rows && rows.length === 0 && <div className="mt-6"><PixelBild name="glocke" scale={4} className="mb-3" /><p className="text-fp-silver/60">Noch keine gespeicherte Suche.</p></div>}
      {rows && rows.length > 0 && (
        <ul className="mt-6 space-y-2">
          {rows.map(s => (
            <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-3">
              <div>
                <Link to={LIST_PATH[s.kind] || '/'} className="font-medium text-fp-silver hover:text-fp-cyan">{s.summary}</Link>
                <p className="text-xs text-fp-silver/60">{s.match_count} Treffer seit dem Speichern{s.last_match_at ? ` · zuletzt ${new Date(s.last_match_at).toLocaleDateString('de-DE')}` : ''}</p>
              </div>
              <div className="flex gap-2">
                <button type="button" onClick={() => toggle(s)} className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 text-xs ${s.notify ? 'border-fp-amber/40 text-fp-amber' : 'border-fp-silver/30 text-fp-silver/60'}`}>
                  {s.notify ? <><Bell className="w-3.5 h-3.5" /> Benachrichtigung an</> : <><BellOff className="w-3.5 h-3.5" /> aus</>}
                </button>
                <button type="button" onClick={() => remove(s)} className="rounded-lg border border-fp-silver/30 px-2 py-1 text-fp-silver/60 hover:text-fp-magenta-50" aria-label="Löschen"><Trash2 className="w-3.5 h-3.5" /></button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
