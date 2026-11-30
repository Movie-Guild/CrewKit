import React from 'react'

// QR-Code als SVG, gezeichnet aus den Zeilen "0"/"1", die der Server liefert (segno, core/handover.qr_rows).
// Kein Bild, keine data:-Adresse, keine zusätzliche Bibliothek. Immer schwarz auf weiß mit Ruhezone (4 Felder), auch im dunklen Design:
// Scanner brauchen den hellen Rand.
const QUIET = 4

export default function QrCode({ rows, label, size = 176 }) {
  if (!Array.isArray(rows) || rows.length === 0) return null
  const n = rows.length
  let d = ''
  rows.forEach((row, y) => {
    let x = 0
    while (x < row.length) {
      if (row[x] === '1') {
        let run = 1
        while (x + run < row.length && row[x + run] === '1') run += 1
        d += `M${x + QUIET} ${y + QUIET}h${run}v1h-${run}z`
        x += run
      } else {
        x += 1
      }
    }
  })
  const box = n + 2 * QUIET
  return (
    <svg role="img" aria-label={label} viewBox={`0 0 ${box} ${box}`} width={size} height={size} shapeRendering="crispEdges"
      className="mx-auto max-w-full rounded bg-white">
      <rect width={box} height={box} fill="#fff" />
      <path d={d} fill="#000" />
    </svg>
  )
}
