"""Namen kuerzen ("Vorname N.") -- eine Stelle fuer alle Orte, an denen andere Personen nur mit Initial erscheinen (Datenschutz).
Randfaelle (2026-11-04): Nachname leer -> kein ". " allein; "ß".upper() ergibt "SS" (zwei Buchstaben) -> Original lassen."""


def initial_of(text):
    char = str(text or '').strip()[:1]
    upper = char.upper()
    return upper if len(upper) == 1 else char


def short_name(first, last):
    first = str(first or '').strip()
    initial = initial_of(last)
    return f'{first} {initial}.'.strip() if initial else first
