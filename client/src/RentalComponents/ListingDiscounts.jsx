import React, { useContext, useEffect, useState } from 'react'
import { Gift } from 'lucide-react'
import ApiUrlContext from '../Api'

// Aktive Rabatte einer Anzeige (2026-10-06, GET /equipment/<id>/discounts) -- macht längere
// Ausleihen, Sammelausleihen und ruhige Zeiten (z. B. Feiertage) sichtbar attraktiv.
function ListingDiscounts({ equipmentId }) {
  const apiUrl = useContext(ApiUrlContext)
  const [rules, setRules] = useState([])
  useEffect(() => {
    if (!equipmentId) return undefined
    let cancelled = false
    fetch(`${apiUrl}equipment/${equipmentId}/discounts`, { credentials: 'include' })
      .then(r => (r.ok ? r.json() : []))
      .then(d => { if (!cancelled) setRules(Array.isArray(d) ? d : []) })
      .catch(() => {})
    return () => { cancelled = true }
  }, [apiUrl, equipmentId])
  if (!rules.length) return null
  return (
    <div className="w-full rounded-lg border border-fp-amber/40 bg-fp-amber/10 px-4 py-3 text-sm">
      <p className="flex items-center gap-2 font-semibold text-fp-amber"><Gift className="w-4 h-4" /> Rabatte</p>
      <ul className="mt-1 space-y-0.5 text-fp-silver/80">
        {rules.map(r => <li key={r.id}>{r.text}</li>)}
      </ul>
    </div>
  )
}

export default ListingDiscounts
