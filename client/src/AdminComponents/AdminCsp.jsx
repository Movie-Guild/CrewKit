import React, { useCallback, useContext, useEffect, useState } from 'react'
import { toast } from 'react-toastify'
import { ShieldCheck } from 'lucide-react'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'

// CSP-Meldungen (2026-10-20): Der Browser meldet, was die Sicherheitsregel (Content-Security-Policy) blockiert hat.
// Seit 2026-10-29 scharf (vorher Beobachtungsmodus). Meldungen aus Browser-Erweiterungen sind harmlos; andere zeigen,
// dass ein Teil der Seite blockiert wird -> client/nginx.conf anpassen. Gezählt ohne IP und ohne Konto.
const EXPLAIN = {
  'script-src': 'Skript', 'style-src': 'Stil', 'img-src': 'Bild', 'connect-src': 'Datenabruf', 'font-src': 'Schrift',
  'frame-src': 'eingebettete Seite', 'worker-src': 'Hintergrund-Skript', 'manifest-src': 'App-Manifest',
}
const looksLikeExtension = (b) => /^(chrome|moz|safari)-extension|^extension/.test(b || '')

export default function AdminCsp({ isSuperAdmin }) {
  const apiUrl = useContext(ApiUrlContext)
  const [rows, setRows] = useState(null)
  const load = useCallback(async () => {
    const { ok, data } = await apiRequest(apiUrl, 'admin/csp')
    setRows(ok && Array.isArray(data) ? data : [])
  }, [apiUrl])
  useEffect(() => { load() }, [load])
  const reset = async () => {
    if (!window.confirm('Alle Zähler leeren und neu beobachten?')) return
    const { ok, data } = await apiRequest(apiUrl, 'admin/csp', 'DELETE')
    if (!ok) return toast.error(errorText(data))
    toast.success('Geleert'); load()
  }
  const own = (rows || []).filter(r => !looksLikeExtension(r.blocked))
  return (
    <div>
      <h2 className="mb-1 flex items-center gap-2 text-xl font-bold text-fp-silver md:text-2xl"><ShieldCheck className="h-6 w-6 text-fp-cyan" /> CSP-Meldungen</h2>
      <p className="mb-3 max-w-3xl text-sm text-fp-silver/70">Was die Sicherheitsregel blockiert hat (scharf seit 29.10.). <strong>Leer oder nur Browser-Erweiterungen</strong> → alles in Ordnung.
        Steht hier eine eigene Seite mit „Skript“, „Bild“ oder „Datenabruf“, funktioniert dort etwas nicht – Claude fragen.</p>
      {rows === null ? <p className="text-sm text-fp-silver/60">Lädt…</p> : (
        <>
          <p className={`mb-3 rounded-lg border p-3 text-sm ${own.length ? 'border-fp-amber/40 bg-fp-amber/10 text-fp-amber' : 'border-green-500/40 bg-green-500/10 text-green-400'}`}>
            {own.length ? `${own.length} Meldung(en) von CrewKit-Seiten – bitte prüfen.` : 'Keine Meldungen von CrewKit-Seiten.'}
          </p>
          <div className="overflow-x-auto rounded-lg border border-fp-cyan/20">
            <table className="w-full text-left text-sm">
              <thead className="bg-fp-dark-100 text-xs text-fp-silver/60"><tr><th className="px-3 py-2">Anzahl</th><th className="px-3 py-2">Art</th><th className="px-3 py-2">Blockiert</th><th className="px-3 py-2">Seite</th><th className="px-3 py-2">Zuletzt</th></tr></thead>
              <tbody>
                {rows.length === 0 && <tr><td colSpan={5} className="px-3 py-4 text-fp-silver/60">Noch keine Meldungen.</td></tr>}
                {rows.map(r => (
                  <tr key={r.id} className={`border-t border-fp-cyan/10 ${looksLikeExtension(r.blocked) ? 'text-fp-silver/55' : 'text-fp-silver'}`}>
                    <td className="px-3 py-1.5 font-semibold">{r.count}</td>
                    <td className="px-3 py-1.5">{EXPLAIN[r.directive] || r.directive}</td>
                    <td className="max-w-[16rem] truncate px-3 py-1.5" title={r.blocked}>{r.blocked}{looksLikeExtension(r.blocked) && ' (Erweiterung)'}</td>
                    <td className="max-w-[12rem] truncate px-3 py-1.5" title={r.page}>{r.page}</td>
                    <td className="px-3 py-1.5 text-xs text-fp-silver/60">{new Date(r.last_seen).toLocaleString('de-DE')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {isSuperAdmin && rows.length > 0 && <button type="button" onClick={reset} className="mt-3 rounded-lg border border-fp-silver/30 px-3 py-1.5 text-sm text-fp-silver/70">Zähler leeren</button>}
        </>
      )}
    </div>
  )
}
