// Mengen- und Dauer-Rückfragen (2026-10-05). Die Absage-Fristen selbst rechnet der Server
// (server/core/rental_policy.py, GET /rental/policy) -- hier nur die "Bist du sicher?"-Regeln.
// Nach Erfahrungen mit echten Ausleihen nur HIER anpassen.

// Ab welcher Stückzahl fragen wir nach -- abhängig vom Wert EINES Stücks.
// Teure Kamera: schon 3 Stück sind ungewöhnlich; Uni-Klemmen: 15 Stück sind normal.
const LISTING_STEPS = [   // beim Einstellen einer Anzeige (strenger)
  { minValue: 1000, ask: 3 },
  { minValue: 300, ask: 6 },
  { minValue: 50, ask: 15 },
  { minValue: 0, ask: 40 },
]
const RENTAL_STEPS = [    // beim Ausleihen (sanfter -- der Bestand ist ja bestätigt)
  { minValue: 1000, ask: 4 },
  { minValue: 300, ask: 8 },
  { minValue: 50, ask: 20 },
  { minValue: 0, ask: 50 },
]
export const RENTAL_DAYS_ASK = 30   // ab so vielen Tagen immer nachfragen

// Online-Zahlung (Stripe) -- in der Beta aus, gleicher Schalter wie PAYMENTS_ENABLED auf dem Server
export const PAYMENTS_ENABLED = false

const euro = (v) => Math.round(v).toLocaleString('de-DE')

export function unusualQuantity(unitValue, quantity, mode = 'rental') {
  const steps = mode === 'listing' ? LISTING_STEPS : RENTAL_STEPS
  const value = Number(unitValue) || 0
  const step = steps.find(s => value >= s.minValue) || steps[steps.length - 1]
  return (Number(quantity) || 0) >= step.ask
}

// EIN Rückfragetext für Menge UND Dauer zusammen (nie zwei getrennte Fragen) -- oder null.
export function unusualRentalText({ name, unitValue, quantity, days, isPlace }) {
  const parts = []
  if (!isPlace && unusualQuantity(unitValue, quantity, 'rental')) {
    parts.push(`${quantity} Stück`)
  }
  if (days >= RENTAL_DAYS_ASK) {
    parts.push(`${days} Tage`)
  }
  if (!parts.length) return null
  const total = (Number(unitValue) || 0) * (isPlace ? 1 : (Number(quantity) || 1))
  return `Du fragst „${name}“ für ${parts.join(' und ')} an.` +
    (total > 0 ? ` Das ist ein Gesamtwert von ca. ${euro(total)} €.` : '') +
    ' Stimmt das so?'
}

export function unusualListingText({ name, unitValue, quantity }) {
  if (!unusualQuantity(unitValue, quantity, 'listing')) return null
  return `Hast du wirklich ${quantity} Stück von „${name || 'diesem Gerät'}“?` +
    (Number(unitValue) > 0 ? ` Bei einem Kaufpreis von ca. ${euro(unitValue)} € pro Stück ist das ungewöhnlich viel.` : '') +
    ' Die Anzahl ist die Obergrenze für alle Anfragen.'
}

export function daysBetween(start, end) {
  if (!start || !end) return 0
  const s = new Date(start)
  const e = new Date(end)
  if (isNaN(s) || isNaN(e)) return 0
  const dayMs = 24 * 60 * 60 * 1000
  const sd = Date.UTC(s.getFullYear(), s.getMonth(), s.getDate())
  const ed = Date.UTC(e.getFullYear(), e.getMonth(), e.getDate())
  return Math.max(Math.round((ed - sd) / dayMs) + 1, 1)
}

export function formatDeadline(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  if (isNaN(d)) return ''
  return d.toLocaleString('de-DE', { weekday: 'short', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' }) + ' Uhr'
}

export function formatCents(cents) {
  return ((Number(cents) || 0) / 100).toLocaleString('de-DE', { style: 'currency', currency: 'EUR' })
}

// Euro-Eingaben (2026-11-21): Cent -> Text fürs Feld („12,5“; leer bei nichts oder 0), Text -> Zahl (deutsche Schreibweise: „1.200,50“, „49,5“) oder null
export const centsToField = (cents) => (cents == null || cents <= 0 ? '' : String(Math.round(cents) / 100).replace('.', ','))
export function fieldToEuro(text) {
  let clean = String(text).trim().replace(/\s/g, '')
  if (/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(clean)) clean = clean.replace(/\./g, '')   // Tausenderpunkte: „1.200“ und „1.200,50“
  clean = clean.replace(',', '.')
  return clean === '' ? null : Number(clean)
}
// Kaution in Worten: „nicht festgelegt“, „keine Kaution“ oder der Betrag
export const depositText = (cents) => (cents == null ? 'nicht festgelegt' : cents === 0 ? 'keine Kaution' : formatCents(cents))

export const TIER_TEXT = {
  klein: '24 Stunden',
  mittel: '72 Stunden',
  gross: '7 Tage',
}
