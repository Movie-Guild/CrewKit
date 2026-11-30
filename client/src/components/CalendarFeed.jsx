import React, { useContext, useEffect, useState } from 'react'
import { CalendarDays, Copy } from 'lucide-react'
import { toast } from 'react-toastify'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'

// "Drehtage im Kalender" (4.11.2026, Fahrplan I22): geheimer Kalender-Link mit allen Drehtagen der eigenen Projekte (nur Team).
// Server: GET/POST /my/calendar-feed, Abruf GET /calendar/drehtage/<Schlüssel>.ics (core/calendar_feed.py). Der Link wird nur
// beim Erstellen angezeigt -- auf dem Server liegt nur sein Hash.
const dateText = (iso) => (iso ? new Date(iso).toLocaleString('de-DE', { dateStyle: 'medium', timeStyle: 'short' }) : '')

function CalendarFeed() {
  const apiUrl = useContext(ApiUrlContext)
  const [info, setInfo] = useState(null)       // { active, created_at, last_used_at } | null = lädt
  const [link, setLink] = useState('')         // nur direkt nach dem Erstellen
  const [busy, setBusy] = useState(false)
  const [confirmNew, setConfirmNew] = useState(false)

  useEffect(() => {
    let cancelled = false
    apiRequest(apiUrl, 'my/calendar-feed').then(({ ok, data }) => { if (!cancelled && ok) setInfo(data) })
    return () => { cancelled = true }
  }, [apiUrl])

  const act = async (action) => {
    setBusy(true)
    const { ok, data } = await apiRequest(apiUrl, 'my/calendar-feed', 'POST', { action })
    setBusy(false)
    if (!ok) { toast.error(errorText(data)); return }
    setConfirmNew(false)
    setInfo({ active: data.active, created_at: data.created_at, last_used_at: data.last_used_at })
    setLink(action === 'create' && data.path ? new URL(`${apiUrl}${data.path}`, window.location.origin).href : '')
    if (action === 'revoke') toast.success('Der Kalender-Link ist abgeschaltet.')
  }

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link)
      toast.success('Link kopiert.')
    } catch {
      toast.error('Kopieren hat nicht geklappt. Markiere den Link und kopiere ihn von Hand.')
    }
  }

  if (!info) return null
  return (
    <div className="mt-8 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4">
      <h4 className="mb-2 flex items-center gap-2 font-semibold text-fp-silver"><CalendarDays className="h-4 w-4" aria-hidden="true" /> Drehtage im Kalender</h4>
      <p className="mb-3 text-sm text-fp-silver/70">
        Alle Drehtage deiner Projekte in deiner Kalender-App (Apple, Google, Thunderbird). Du bekommst einen geheimen Link.
        Wer ihn kennt, sieht Projekt, Tag, Uhrzeit und Ort – gib ihn nicht weiter. Kalender-Dienste wie Google rufen den Link auf
        ihren eigenen Servern ab und speichern die Termine dort. Notfallkontakt, Notizen und Team-Namen stehen nicht darin.
        Der Link hört auf, wenn du dein Passwort änderst oder dich auf allen Geräten abmeldest. Wirst du aus einem Projekt entfernt,
        verschwinden dessen Termine beim nächsten Abgleich deiner Kalender-App (bei Google bis zu einem Tag).
      </p>

      {link && (
        <div className="mb-3 rounded-lg border border-fp-amber/40 bg-fp-dark-100 p-3">
          <p className="mb-2 text-sm font-medium text-fp-amber">Dein Link – er wird nur jetzt angezeigt:</p>
          <input readOnly value={link} aria-label="Kalender-Link" onFocus={(e) => e.target.select()}
            className="w-full rounded-lg border border-fp-cyan/30 bg-fp-dark px-3 py-2 text-sm text-fp-silver outline-none focus:border-fp-cyan" />
          <div className="mt-2 flex flex-wrap gap-2">
            <button type="button" onClick={copy} className="inline-flex items-center gap-1.5 rounded-lg bg-fp-amber px-3 py-1.5 text-sm font-semibold text-fp-dark hover:bg-fp-cyan">
              <Copy className="h-4 w-4" aria-hidden="true" /> Kopieren
            </button>
            <a href={link.replace(/^https?:/, 'webcal:')} className="rounded-lg border border-fp-cyan/40 px-3 py-1.5 text-sm text-fp-cyan hover:bg-fp-cyan/10">In Kalender-App öffnen</a>
          </div>
          <p className="mt-2 text-xs text-fp-silver/60">
            Google Kalender: „Weitere Kalender“ → „Per URL“ → Link einfügen. Verloren? Dann erstelle einen neuen Link; der alte geht danach nicht mehr.
          </p>
        </div>
      )}

      {info.active ? (
        <div className="space-y-2">
          <p className="text-sm text-fp-silver/80">
            Link aktiv seit {dateText(info.created_at)}.{' '}
            {info.last_used_at ? `Zuletzt abgerufen: ${dateText(info.last_used_at)}.` : 'Noch nicht abgerufen.'}
          </p>
          {confirmNew ? (
            <div className="flex flex-wrap items-center gap-2 text-sm text-fp-silver">
              <span>Der alte Link geht dann nicht mehr. Neuen Link erstellen?</span>
              <button type="button" disabled={busy} onClick={() => act('create')} className="rounded-lg bg-fp-amber px-3 py-1.5 font-semibold text-fp-dark hover:bg-fp-cyan disabled:opacity-50">Ja, neu erstellen</button>
              <button type="button" onClick={() => setConfirmNew(false)} className="rounded-lg border border-fp-cyan/30 px-3 py-1.5 hover:bg-fp-dark-100">Abbrechen</button>
            </div>
          ) : (
            <div className="flex flex-wrap gap-2">
              <button type="button" disabled={busy} onClick={() => setConfirmNew(true)} className="rounded-lg border border-fp-cyan/40 px-4 py-2 text-sm text-fp-cyan hover:bg-fp-cyan/10 disabled:opacity-50">Neuen Link erstellen</button>
              <button type="button" disabled={busy} onClick={() => act('revoke')} className="rounded-lg border border-fp-magenta/50 px-4 py-2 text-sm text-fp-magenta-50 hover:bg-fp-magenta-200 hover:text-white disabled:opacity-50">Abschalten</button>
            </div>
          )}
        </div>
      ) : (
        <button type="button" disabled={busy} onClick={() => act('create')}
          className="inline-flex items-center gap-2 rounded-lg border border-fp-cyan/40 px-4 py-2 text-sm text-fp-cyan hover:bg-fp-cyan/10 disabled:opacity-50">
          <CalendarDays className="h-4 w-4" aria-hidden="true" /> {busy ? 'Einen Moment …' : 'Kalender-Link erstellen'}
        </button>
      )}
    </div>
  )
}

export default CalendarFeed
