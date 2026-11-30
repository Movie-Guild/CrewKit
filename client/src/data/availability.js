// Crew-Verfügbarkeit (2026-10-20, Vorbild Crew United/Mandy): gleiche Schlüssel wie WEEKDAYS in
// server/core/profile_fields.py. Gäste bekommen die Felder nicht (server/core/privacy.py).
export const WEEKDAYS = [['mo', 'Mo'], ['di', 'Di'], ['mi', 'Mi'], ['do', 'Do'], ['fr', 'Fr'], ['sa', 'Sa'], ['so', 'So']]
const JS_DAY = ['so', 'mo', 'di', 'mi', 'do', 'fr', 'sa']   // Date.getDay(): 0 = Sonntag

export const parseDays = (value) => (value ? String(value).split(',').filter(Boolean) : [])

// Kurztext für Profil und Personen-Liste, z. B. "Sa, So · ab 01.11. · abends"
export function availabilityText(person) {
  if (!person) return ''
  const days = parseDays(person.available_days)
  const parts = []
  if (days.length === 7) parts.push('jeden Tag')
  else if (days.length) parts.push(WEEKDAYS.filter(([k]) => days.includes(k)).map(([, l]) => l).join(', '))
  if (person.available_from) {
    const d = new Date(`${person.available_from}T00:00:00`)
    if (d > new Date()) parts.push(`ab ${d.toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit' })}`)
  }
  if (person.available_note) parts.push(person.available_note)
  return parts.join(' · ')
}

// Ist die Person an diesem Tag (JJJJ-MM-TT) frei? Ohne Angaben: unbekannt -> false (Filter zeigt nur, wer etwas angegeben hat)
export function availableOn(person, isoDay) {
  if (!person || !isoDay) return true
  const days = parseDays(person.available_days)
  if (!days.length && !person.available_from) return false
  if (person.available_from && person.available_from > isoDay) return false
  if (days.length && !days.includes(JS_DAY[new Date(`${isoDay}T00:00:00`).getDay()])) return false
  return true
}
