import React from 'react'

// „Bringt mit: Kamera, Ton“ (2026-11-07): Kategorien der aktiven Anzeigen mit „Ich bringe es selbst mit“ (availability_type
// with_owner, nur Equipment). Für Profile; die Crew-Liste bekommt dieselbe Angabe vom Server (routes/people.py, brings).
export function bringsOf(items) {
  const names = (items || [])
    .filter(e => (e.listing_type || 'equipment') === 'equipment' && e.availability_type === 'with_owner'
      && e.is_active !== false && (e.intent || 'offer') !== 'request')
    .map(e => e.type).filter(Boolean)
  return [...new Set(names)].slice(0, 4)
}

function BringsChip({ items, className = '' }) {
  const names = bringsOf(items)
  if (!names.length) return null
  return (
    <p className={`inline-flex max-w-full items-center gap-1.5 rounded-md border border-fp-amber/30 bg-fp-amber/10 px-2 py-1 text-xs text-fp-amber ${className}`}
      title="Bringt dieses Equipment selbst zum Dreh mit (wird nicht verliehen)">
      🎬 <span className="truncate">Bringt mit: {names.join(', ')}</span>
    </p>
  )
}

export default BringsChip
