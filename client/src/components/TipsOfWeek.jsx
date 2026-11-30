import React, { useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import ApiUrlContext from '../Api'
import { imgProps, SIZES } from '../utils/images'

// Tipp der Woche (2026-10-22): von der Moderation ausgewählte Anzeigen, oben in Entdecken (server core/listing_promo.py).
// Ohne Tipps erscheint nichts.
export default function TipsOfWeek({ listingType = 'all' }) {
  const apiUrl = useContext(ApiUrlContext)
  const [tips, setTips] = useState([])
  useEffect(() => {
    fetch(`${apiUrl}equipment/tips`).then(r => (r.ok ? r.json() : [])).then(d => setTips(Array.isArray(d) ? d : [])).catch(() => {})
  }, [apiUrl])
  const shown = tips.filter(t => listingType === 'all' || (t.listing_type || 'equipment') === listingType)
  if (!shown.length) return null
  return (
    <section aria-label="Tipp der Woche" className="mb-3">
      <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-fp-amber">⭐ Tipp der Woche</p>
      <div className="flex gap-2 overflow-x-auto pb-1">
        {shown.map(t => (
          <Link key={t.id} to={`/equipment/${t.id}`}
            className="flex w-64 shrink-0 items-center gap-3 rounded-lg border border-fp-amber/40 bg-fp-amber/5 p-2 hover:border-fp-amber">
            <span className="h-14 w-14 shrink-0 overflow-hidden rounded-md bg-fp-dark-100">
              {t.equipment_image && <img alt="" className="h-full w-full object-cover" {...imgProps(t.equipment_image, SIZES.thumb)} />}
            </span>
            <span className="min-w-0">
              <span className="block truncate text-sm font-semibold text-fp-silver">{t.name}</span>
              <span className="block truncate text-xs text-fp-silver/60">{[t.sub_type || t.type, t.city].filter(Boolean).join(' · ')}</span>
              {t.note && <span className="block truncate text-xs text-fp-amber/80">{t.note}</span>}
            </span>
          </Link>
        ))}
      </div>
    </section>
  )
}
