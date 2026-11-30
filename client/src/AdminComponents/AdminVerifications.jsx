import React, { useCallback, useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'react-toastify'
import { IdCard } from 'lucide-react'
import ApiUrlContext from '../Api'
import { apiRequest, errorText } from '../utils/apiRequest'
import { profilePath } from '../utils/links'

// Ausweis-Prüfungen (2026-10-20): wer hat das Abzeichen „Ausweis geprüft“, bis wann, wer hat geprüft; Widerrufen mit Grund.
// Prüfen selbst geht weiter auf dem Profil (Knopf „Ausweis geprüft“), weil die Person dabei vor Ort ist.
export default function AdminVerifications() {
  const apiUrl = useContext(ApiUrlContext)
  const [rows, setRows] = useState([])
  const load = useCallback(async () => {
    const { ok, data } = await apiRequest(apiUrl, 'admin/verifications')
    setRows(ok && Array.isArray(data) ? data : [])
  }, [apiUrl])
  useEffect(() => { load() }, [load])
  const revoke = async (r) => {
    const reason = window.prompt(`Prüfung von ${r.person.name} widerrufen – Grund (geht an die Person):`)
    if (reason === null) return
    const { ok, data } = await apiRequest(apiUrl, `admin/verification/${r.id}/revoke`, 'POST', { reason })
    if (!ok) return toast.error(errorText(data))
    toast.success('Widerrufen'); load()
  }
  const now = new Date()
  return (
    <div>
      <h2 className="mb-1 flex items-center gap-2 text-xl font-bold text-fp-silver md:text-2xl"><IdCard className="h-6 w-6 text-fp-cyan" /> Ausweis-Prüfungen</h2>
      <p className="mb-3 text-sm text-fp-silver/60">Neue Prüfung: auf dem Profil der Person „Ausweis geprüft“ wählen (nur vor Ort, keine Kopie, keine Nummer).</p>
      <ul className="divide-y divide-fp-cyan/10 rounded-lg border border-fp-cyan/20">
        {rows.length === 0 && <li className="p-4 text-sm text-fp-silver/60">Noch keine Prüfungen.</li>}
        {rows.map(r => {
          const expired = r.expires_at && new Date(r.expires_at) < now
          return (
            <li key={r.id} className="flex flex-wrap items-center gap-2 bg-fp-dark-50 px-3 py-2 text-sm">
              <Link to={profilePath(r.person.type, r.person.id)} className="text-fp-cyan">{r.person.name}</Link>
              <span className={`text-xs ${r.status === 'revoked' ? 'text-fp-magenta-50' : expired ? 'text-fp-amber' : 'text-green-400'}`}>
                {r.status === 'revoked' ? 'widerrufen' : expired ? 'abgelaufen' : 'gültig'}</span>
              <span className="text-xs text-fp-silver/60">bis {r.expires_at ? new Date(r.expires_at).toLocaleDateString('de-DE') : '?'} · geprüft von {r.verified_by || '?'}
                {r.verified_at ? ` am ${new Date(r.verified_at).toLocaleDateString('de-DE')}` : ''}</span>
              {r.status !== 'revoked' && <button type="button" onClick={() => revoke(r)} className="ml-auto rounded border border-fp-magenta/40 px-2 py-0.5 text-xs text-fp-magenta-50">Widerrufen</button>}
            </li>
          )
        })}
      </ul>
    </div>
  )
}
