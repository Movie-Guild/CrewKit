import React from 'react'

// Lade-Platzhalter (2026-10-20, Vorbild Instagram/Airbnb): graue Flächen in der Form des Inhalts statt "Lädt…" oder
// Kreisel -- die Seite wirkt schneller und springt nicht. Bewegung nur, wenn das Gerät sie nicht abgeschaltet hat.

const block = 'rounded bg-fp-dark-100 animate-pulse motion-reduce:animate-none'

export function SkeletonText({ lines = 3, className = '' }) {
  return (
    <div className={`space-y-2 ${className}`} aria-hidden="true">
      {Array.from({ length: lines }, (_, i) => <div key={i} className={`h-3 ${block}`} style={{ width: `${90 - i * 15}%` }} />)}
    </div>
  )
}

// Wie ProductCard: Handy = Zeile mit kleinem Bild links, ab 768 px = Karte mit Bild oben
export function SkeletonCards({ count = 8, label = 'Anzeigen werden geladen' }) {
  return (
    <div role="status" aria-label={label} className="grid grid-cols-1 gap-3 sm:grid-cols-2 md:gap-4 lg:grid-cols-3 xl:grid-cols-4">
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="flex overflow-hidden rounded-lg border border-fp-cyan/10 bg-fp-dark-50 md:block">
          <div className={`h-[5.5rem] w-24 shrink-0 md:h-48 md:w-full ${block} rounded-none`} />
          <div className="flex-1 space-y-2 p-3">
            <div className={`h-4 w-3/4 ${block}`} />
            <div className={`h-3 w-1/2 ${block}`} />
            <div className={`h-3 w-1/3 ${block}`} />
          </div>
        </div>
      ))}
      <span className="sr-only">{label} …</span>
    </div>
  )
}

// Listen-Zeilen (Nachrichten, Personen): Rund-Bild + zwei Zeilen
export function SkeletonRows({ count = 6, label = 'Wird geladen' }) {
  return (
    <div role="status" aria-label={label} className="space-y-2">
      {Array.from({ length: count }, (_, i) => (
        <div key={i} className="flex items-center gap-3 rounded-lg border border-fp-cyan/10 bg-fp-dark-50 p-3">
          <div className={`h-10 w-10 shrink-0 rounded-full ${block}`} />
          <div className="flex-1 space-y-2">
            <div className={`h-3.5 w-2/5 ${block}`} />
            <div className={`h-3 w-3/4 ${block}`} />
          </div>
        </div>
      ))}
      <span className="sr-only">{label} …</span>
    </div>
  )
}

// Detailseite: großes Bild, Titel, Text
export function SkeletonDetail({ label = 'Seite wird geladen' }) {
  return (
    <div role="status" aria-label={label} className="mx-auto max-w-5xl p-4 md:p-8">
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className={`h-56 w-full sm:h-80 ${block}`} />
        <div className="space-y-4">
          <div className={`h-3 w-1/3 ${block}`} />
          <div className={`h-7 w-3/4 ${block}`} />
          <SkeletonText lines={4} />
          <div className={`h-11 w-full ${block}`} />
        </div>
      </div>
      <span className="sr-only">{label} …</span>
    </div>
  )
}
