import React, { useContext, useEffect, useState } from 'react'
import { Link } from 'react-router'
import ApiUrlContext from '../Api'
import { imgProps, SIZES } from '../utils/images'

// "Passt dazu" (2026-10-20, Vorbild Amazon/ShareGrid, server core/related.py): Akkus, Objektive, Stative … zum Gerät,
// zuerst was andere wirklich zusammen angefragt haben, dann vom selben Anbieter (eine Abholung), dann in der Nähe.
export default function RelatedListings({ equipmentId }) {
  const apiUrl = useContext(ApiUrlContext)
  const [items, setItems] = useState([])
  useEffect(() => {
    if (!equipmentId) return
    fetch(`${apiUrl}equipment/${equipmentId}/related`, { credentials: 'include' }).then(r => (r.ok ? r.json() : [])).then(d => setItems(Array.isArray(d) ? d : [])).catch(() => setItems([]))
  }, [apiUrl, equipmentId])
  if (items.length === 0) return null
  return (
    <section className="mx-auto max-w-7xl px-4 pb-6 md:px-8" aria-labelledby="related-title">
      <h2 id="related-title" className="mb-2 text-lg font-semibold text-fp-silver">Passt dazu</h2>
      <div className="no-scrollbar -mx-1 flex gap-3 overflow-x-auto px-1 pb-1">
        {items.map(item => (
          <Link key={item.id} to={`/equipment/${item.id}`} className="w-40 shrink-0 overflow-hidden rounded-lg border border-fp-cyan/20 bg-fp-dark-50 hover:border-fp-cyan/50 md:w-48">
            <div className="h-24 bg-fp-dark-100 md:h-28">
              {item.equipment_image ? <img alt="" className="h-full w-full object-cover" {...imgProps(item.equipment_image, SIZES.thumb)} />
                : <span className="flex h-full items-center justify-center text-2xl text-fp-silver/20">📷</span>}
            </div>
            <div className="p-2">
              <p className="truncate text-sm font-medium text-fp-silver">{item.name}</p>
              <p className="truncate text-xs text-fp-silver/60">{item.sub_type || item.type}</p>
              <p className="mt-1 truncate text-[11px] text-fp-cyan">{item.reason}</p>
            </div>
          </Link>
        ))}
      </div>
    </section>
  )
}
