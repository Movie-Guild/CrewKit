import React, { useContext, useState } from 'react'
import { Download } from 'lucide-react'
import { toast } from 'react-toastify'
import ApiUrlContext from '../Api'
import { getCookie } from '../utils/apiRequest'

// "Meine Daten herunterladen" (30.10.2026, DSGVO Art. 15/20): alles, was CrewKit zu dir gespeichert hat, als JSON-Datei.
// Server: POST /my/data-export (core/data_export.py). Zur Sicherheit nur mit Passwort (+ Code, wenn Zwei-Faktor an ist).
function DataExport() {
  const apiUrl = useContext(ApiUrlContext)
  const [open, setOpen] = useState(false)
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [needsCode, setNeedsCode] = useState(false)
  const [busy, setBusy] = useState(false)

  const download = async () => {
    setBusy(true)
    try {
      const res = await fetch(`${apiUrl}my/data-export`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'X-CSRF-TOKEN': getCookie('csrf_access_token'), 'Content-Type': 'application/json' },
        body: JSON.stringify({ password, code: code || undefined }),
      })
      if (!res.ok) {
        const err = await res.json().catch(() => ({}))
        if (err.needs_code) setNeedsCode(true)
        toast.error(err.error || 'Das hat leider nicht geklappt. Bitte versuche es später noch einmal.')
        return
      }
      const blob = await res.blob()
      const link = document.createElement('a')
      link.href = URL.createObjectURL(blob)
      link.download = `crewkit-meine-daten-${new Date().toISOString().slice(0, 10)}.json`
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(link.href)
      toast.success('Deine Daten sind heruntergeladen.')
      setOpen(false)
      setPassword('')
      setCode('')
      setNeedsCode(false)
    } catch {
      toast.error('Keine Verbindung zum Server.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="mt-8 rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4">
      <h4 className="mb-2 font-semibold text-fp-silver">Meine Daten herunterladen</h4>
      <p className="mb-3 text-sm text-fp-silver/70">
        Eine Datei mit allem, was wir zu dir gespeichert haben: Profil, Anzeigen, Ausleihen, Nachrichten, Bewertungen, Projekte.
        Andere Personen erscheinen nur mit Vornamen und Initial. Passwörter und Sicherheitsschlüssel sind nicht enthalten.
      </p>
      {!open ? (
        <button type="button" onClick={() => setOpen(true)}
          className="inline-flex items-center gap-2 rounded-lg border border-fp-cyan/40 px-4 py-2 text-sm text-fp-cyan hover:bg-fp-cyan/10">
          <Download className="h-4 w-4" aria-hidden="true" /> Daten herunterladen
        </button>
      ) : (
        <div className="flex max-w-sm flex-col gap-2">
          <label htmlFor="export-pw" className="text-sm text-fp-silver/80">Zur Bestätigung: dein Passwort</label>
          <input id="export-pw" type="password" autoComplete="current-password" value={password}
            onChange={(e) => setPassword(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && password) { e.preventDefault(); download() } }}
            className="rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan" />
          {needsCode && (
            <input aria-label="Code aus der Authenticator-App" inputMode="numeric" autoComplete="one-time-code" value={code}
              onChange={(e) => setCode(e.target.value)} placeholder="Code aus der App"
              onKeyDown={(e) => { if (e.key === 'Enter' && password) { e.preventDefault(); download() } }}
              className="rounded-lg border border-fp-cyan/30 bg-fp-dark-100 px-3 py-2 text-fp-silver outline-none focus:border-fp-cyan" />
          )}
          <div className="flex gap-2">
            <button type="button" disabled={!password || busy} onClick={download}
              className="rounded-lg bg-fp-amber px-4 py-2 text-sm font-semibold text-fp-dark hover:bg-fp-cyan disabled:opacity-50">
              {busy ? 'Einen Moment …' : 'Herunterladen'}
            </button>
            <button type="button" onClick={() => { setOpen(false); setPassword(''); setCode('') }}
              className="rounded-lg border border-fp-cyan/30 px-4 py-2 text-sm text-fp-silver hover:bg-fp-dark-100">Abbrechen</button>
          </div>
        </div>
      )}
    </div>
  )
}

export default DataExport
