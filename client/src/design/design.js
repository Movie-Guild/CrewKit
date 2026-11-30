// Design-Schalter (27.11.2026, Plan: design/2026-11-27_Designsprache/META_PLAN.md im Doku-Ordner).
// 'pixel'   = "Pixelkiste" (Standard seit 27.11.2026): Pixel-Rahmen, eigene Pixel-Schrift, Pixel-Symbole und -Fuellbilder.
// 'klassik' = das Neon-Design bis 11/2026 (Sicherung). Alle Pixel-Regeln haengen an [data-design="pixel"] (index.css),
//             die alten Farben an [data-design="klassik"]; Bausteine wie PixelIcon zeigen dort wieder ihr altes Symbol.
// Zurueck zum alten Design fuer ALLE: in src/design/standard.json "klassik" eintragen UND in server/core/design.py DESIGN = 'klassik'
// (Google-Seiten, Ratgeber-Bilder; seo_check prueft, dass beide gleich sind), pushen. Beim Bau legt vite.config.mjs dann auch
// die alten App-Symbole und das alte Vorschaubild zurueck (design-klassik/public/). Einmalig auch: VITE_DESIGN=klassik beim Bau.
// Nur im eigenen Browser vergleichen: Adresse mit ?design=klassik (zurueck mit ?design=pixel) -- der Browser merkt es sich.
// Ganz alter Stand des Codes: Git-Tag design-klassik-2026-11-27.
import STANDARD_DATEI from './standard.json'

export const DESIGNS = ['pixel', 'klassik']
const AUS_DEM_BAU = import.meta.env.VITE_DESIGN
export const STANDARD = [AUS_DEM_BAU, STANDARD_DATEI.design].find((d) => DESIGNS.includes(d)) || 'pixel'
const FENSTERFARBE = { pixel: '#15121F', klassik: '#0A0E27' }   // theme-color (Handy-Leiste), wie index.html
const MERKER = 'crewkit-design'

export function startDesign() {
  let wahl = STANDARD
  try {
    const frage = new URLSearchParams(window.location.search).get('design')
    if (DESIGNS.includes(frage)) window.localStorage.setItem(MERKER, frage)
    const gemerkt = window.localStorage.getItem(MERKER)
    if (DESIGNS.includes(gemerkt)) wahl = gemerkt
  } catch {
    // privates Fenster / Speicher gesperrt: Standard
  }
  document.documentElement.dataset.design = wahl
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', FENSTERFARBE[wahl])
  return wahl
}

export const aktuellesDesign = () => (typeof document !== 'undefined' && document.documentElement.dataset.design) || STANDARD
export const istPixel = () => aktuellesDesign() === 'pixel'

// Design-Farbe als Text (z. B. 'rgb(124,196,255)') fuer Stellen, die kein var() verstehen: Leaflet-Formen, SVG-Attribute.
// name = Variable ohne '--', z. B. 'fp-cyan' (Tripel) oder 'px-lila' (Hex).
export function farbe(name) {
  const wert = getComputedStyle(document.documentElement).getPropertyValue(`--${name}`).trim()
  return /^\d/.test(wert) ? `rgb(${wert.split(/\s+/).join(',')})` : wert
}
