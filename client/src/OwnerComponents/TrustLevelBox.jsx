import React, { useContext, useEffect, useState } from 'react'
import { TrendingUp } from 'lucide-react'
import ApiUrlContext from '../Api'

// „Dein Vertrauen“ im eigenen Profil (Paket 3, B8, 2026-11-07, Server: GET /my/trust-level, core/trust_level.py).
// Neue Konten dürfen zuerst nur Geräte bis zu einer kleinen Wertgrenze anfragen; sie wächst mit abgeschlossenen Ausleihen.
const euro = (n) => `${Number(n).toLocaleString('de-DE')} €`

function TrustLevelBox() {
  const apiUrl = useContext(ApiUrlContext)
  const [data, setData] = useState(null)
  useEffect(() => {
    fetch(`${apiUrl}my/trust-level`, { credentials: 'include' }).then(r => (r.ok ? r.json() : null)).then(setData).catch(() => {})
  }, [apiUrl])
  if (!data) return null
  return (
    <div className="rounded-lg border border-fp-cyan/20 bg-fp-dark-50 p-4 text-sm">
      <p className="flex items-center gap-2 font-semibold text-fp-silver"><TrendingUp className="h-4 w-4 text-fp-cyan" /> Dein Vertrauen: Stufe „{data.name}“</p>
      <ol className="mt-2 flex flex-wrap gap-1.5" aria-label="Stufen">
        {(data.levels || []).map(l => (
          <li key={l.stage} className={`rounded-full border px-2.5 py-0.5 text-xs ${l.stage === data.stage ? 'border-fp-cyan bg-fp-cyan/10 text-fp-cyan' : 'border-fp-silver/20 text-fp-silver/60'}`}>
            {l.name} · {l.limit_eur == null ? 'ohne Grenze' : `bis ${euro(l.limit_eur)}`}
          </li>
        ))}
      </ol>
      <p className="mt-2 text-fp-silver/80">
        {data.limit_eur == null ? 'Du kannst Geräte ohne Wertgrenze anfragen.' : `Du kannst Geräte bis ${euro(data.limit_eur)} Wert anfragen.`}
        {' '}Bei Bekannten der Verleih-Seite (Verbindung, gemeinsames Projekt, gleiche Institution) gilt keine Grenze.
      </p>
      {data.next && <p className="mt-1 text-fp-silver/80">{data.next}</p>}
      <p className="mt-1 text-xs text-fp-silver/60">Abgeschlossene Ausleihen als Mieter:in: {data.completed}{data.verified ? ' · Ausweis geprüft' : ''}. Das schützt alle Verleihenden, auch dich.</p>
    </div>
  )
}

export default TrustLevelBox
