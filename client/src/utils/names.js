// Namen kürzen, ohne Zeichen zu zerreißen (4.11.2026, Randfall-Runde): Der alte Weg (erstes Zeichen per charAt) liefert nur eine UTF-16-Hälfte -- bei einem Emoji
// (oder Zeichen außerhalb der Grundebene) am Namensanfang entstand ein kaputtes "�". `Array.from` zerlegt nach ganzen Zeichen.
export const firstChar = (text) => Array.from(String(text ?? '').trim())[0] || ''

export const firstChars = (text, n) => Array.from(String(text ?? '').trim()).slice(0, n).join('')

// "Vorname N." -- die einzige Form, in der andere Personen mit Namen erscheinen (Datenschutz)
export const shortPersonName = (firstName, lastName, fallbackFirst = '') => {
  const initial = firstChar(lastName)
  return `${String(firstName || fallbackFirst).trim()}${initial ? ` ${initial.toUpperCase()}.` : ''}`.trim()
}
