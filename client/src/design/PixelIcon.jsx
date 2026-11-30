import React from 'react'
import { AKZENT, EMOJI_ZU_PIXEL, ICONS } from './pixelIcons'
import { istPixel } from './design'

// Zeichen im Raster -> CSS-Klasse (Farbe in design/pixel.css, damit es auch ohne var() in SVG-Attributen geht)
const KLASSE = { '#': 'k', a: 'a', g: 'g', w: 'w' }
const CACHE = {}

function rechtecke(name) {
  if (CACHE[name]) return CACHE[name]
  const out = []
  ICONS[name].forEach((row, y) => {
    let x = 0
    while (x < row.length) {
      const cls = KLASSE[row[x]]
      if (!cls) { x += 1; continue }
      let end = x
      while (end < row.length && row[end] === row[x]) end += 1
      out.push([x, y, end - x, cls])
      x = end
    }
  })
  CACHE[name] = out
  return out
}

// Pixel-Symbol 16x16 (design/pixelIcons.js). scale = ganze Zahl (1 = 16 px, 2 = 32 px), damit die Pixel scharf bleiben.
// label -> Bild mit Namen; ohne label nur Schmuck (aria-hidden). klassik = was im alten Design hier stand (lucide-Symbol, Emoji):
// im Design "klassik" wird es statt des Pixel-Symbols gezeigt (Schalter: design/design.js).
// tinte = Konturfarbe (z. B. dunkel auf gelbem Knopf), sonst die helle Schriftfarbe.
export default function PixelIcon({ name, scale = 2, label, klassik = null, akzent, tinte, className = '' }) {
  if (klassik !== null && !istPixel()) return klassik
  if (!ICONS[name]) return klassik
  const size = 16 * scale
  const a11y = label ? { role: 'img', 'aria-label': label } : { 'aria-hidden': true, focusable: 'false' }
  const farben = { '--px-akzent': akzent || AKZENT[name] || 'var(--px-gelb)', ...(tinte ? { '--px-ink': tinte } : {}) }
  return (
    <svg {...a11y} viewBox="0 0 16 16" width={size} height={size} shapeRendering="crispEdges"
      className={`ck-pixel shrink-0 ${className}`} style={farben}>
      {rechtecke(name).map(([x, y, w, cls]) => <rect key={`${x}-${y}`} x={x} y={y} width={w} height={1} className={cls} />)}
    </svg>
  )
}

// Kategorie-Emoji aus data/equipmentTaxonomy.js -> Pixel-Symbol. Im alten Design oder ohne Zuordnung bleibt das Emoji.
export function KategorieSymbol({ emoji, scale = 1, className = '' }) {
  const name = EMOJI_ZU_PIXEL[emoji]
  if (!emoji) return null
  if (!name || !istPixel()) return <span className={className} aria-hidden="true">{emoji}</span>
  return <PixelIcon name={name} scale={scale} className={className} />
}

// Fuellbild: ein Symbol sehr grob (gross skaliert) mit Boden und zwei blinkenden Funken -- fuer leere Seiten und Anzeigen ohne Foto.
// Nur im Pixel-Design; im alten Design steht dort, was vorher stand (klassik).
export function PixelBild({ name, scale = 6, klassik = null, className = '' }) {
  if (!istPixel()) return klassik
  return (
    <span className={`ck-fuellbild ${className}`} aria-hidden="true">
      <PixelIcon name={name} scale={scale} />
      <span className="ck-boden" />
    </span>
  )
}
