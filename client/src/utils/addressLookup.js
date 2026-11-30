// Adress-Hilfen fuer Formulare (Nutzerfeedback 2026-09-29: "man muss nicht Stadt und Bundesland manuell eingeben, wenn man
// schon die PLZ hat"). Seit 2026-10-29 (Audit F148): KEINE Abrufe mehr direkt von Browser zu Drittdiensten -- die kannten IP
// und halb getippte Adressen jeder Person, und Nominatim verbietet Vorschlaege beim Tippen.
// PLZ -> Ort aus den eingebauten Daten, sonst ueber unseren Server; Strassen-Vorschlaege nur auf Knopfdruck ueber unseren Server
// (server/core/geocode.py: 1 Abruf/Sekunde, Zwischenspeicher, eigener User-Agent).
import { apiRequest, errorText } from './apiRequest'

const API = import.meta.env.VITE_API_URL
let plzIndex = null

// Eingebaute PLZ-Daten (Auswahl je Stadt, ca. 2 750 PLZ) -- erst beim ersten Bedarf geladen
async function builtInPlz(plz) {
  if (!plzIndex) {
    const { default: data } = await import('../data/germanPlzData')
    plzIndex = new Map(data.map((entry) => [entry.plz, entry]))
  }
  return plzIndex.get(plz)
}

// PLZ -> { city, state } oder null. Nur bei vollstaendiger 5-stelliger PLZ aufrufen.
export async function lookupPlz(plz) {
  if (!/^\d{5}$/.test(plz)) return null
  const known = await builtInPlz(plz)
  if (known) return { city: known.city, state: known.state }
  const res = await apiRequest(API, `geo/ort?plz=${plz}`)
  return res.ok && res.data.city ? { city: res.data.city, state: res.data.state || '' } : null
}

// Strassen-Vorschlaege -> { items: [{ street, postal_code, city, state }], error: '' }. Nur auf Knopfdruck (nicht beim Tippen).
export async function searchStreets(query) {
  if (!query || query.trim().length < 4) return { items: [], error: '' }
  const res = await apiRequest(API, `geo/search?q=${encodeURIComponent(query.trim())}`)
  if (!res.ok) return { items: [], error: errorText(res.data, 'Die Ortssuche hat nicht geklappt.') }
  return { items: res.data.items || [], error: '' }
}
