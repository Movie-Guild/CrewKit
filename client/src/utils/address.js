// Anschrift in einer Zeile ("Straße 1, Hinterhaus, 40213 Düsseldorf, NRW"). Leere Teile fallen weg: Andere bekommen
// Strasse und PLZ nur, wenn die Person das erlaubt (server/core/privacy.py) -- vorher stand dort "null" (29.11.2026).
export function addressLine(person) {
    const { address, address_line_2, postal_code, city, state } = person || {}
    return [address, address_line_2, [postal_code, city].filter(Boolean).join(' '), state].filter(Boolean).join(', ')
}
