"""Eingaben aus JSON/Abfrage sicher lesen (2026-11-04, Randfall-Sonde tools/fuzz_probe.py).

Vorher stand an ~50 Stellen `(data.get('feld') or '').strip()`: kam statt Text eine Zahl oder Liste (nie aus der Oberflaeche, aber aus jedem
Skript), brach die Route mit `AttributeError` (500) ab -- auch /login und /users. `clean_text()` liefert immer einen Text; bei einem falschen Typ
wird `BadInput` geworfen, das core/input_guard.py in eine saubere 400-Antwort verwandelt.
"""


class BadInput(ValueError):
    """Eingabe hat den falschen Typ (z. B. Zahl statt Text). Wird zu 400 "Ungültige Eingabe"."""


def clean_text(value, default=''):
    """Text ohne Rand-Leerzeichen. None/leer/False/0 -> default (wie `(x or '')`), Text -> getrimmt, alles andere -> BadInput."""
    if value is None or value is False or value == 0 or value == '' or value == [] or value == {}:
        return default
    if isinstance(value, str):
        return value.strip()
    raise BadInput(f'Text erwartet, bekommen: {type(value).__name__}')


def mapping(value):
    """Objekt ({...}) oder leeres Objekt; alles andere -> BadInput (statt `'int' object has no attribute 'get'`)."""
    if value is None or value == '' or value is False or value == 0 or value == []:
        return {}
    if isinstance(value, dict):
        return value
    raise BadInput(f'Objekt erwartet, bekommen: {type(value).__name__}')


def number(value, default=None, lo=None, hi=None, integer=True):
    """Zahl (Text wie "5" geht auch) oder default; ausserhalb [lo, hi] oder kein Zahlwert -> BadInput. Bool zaehlt nicht als Zahl."""
    if value is None or value == '':
        return default
    if isinstance(value, bool):
        raise BadInput('Zahl erwartet')
    if integer and isinstance(value, float) and (not value.is_integer()):
        raise BadInput('ganze Zahl erwartet')   # 1.5 wird nicht still zu 1
    try:
        number_ = int(value) if integer else float(value)
    except (TypeError, ValueError, OverflowError):
        raise BadInput('Zahl erwartet')
    if isinstance(number_, float) and number_ != number_ or number_ in (float('inf'), float('-inf')):   # "nan", "inf", "Infinity" sind Text, der float() besteht (2026-11-21, F239)
        raise BadInput('Zahl erwartet')
    if (lo is not None and number_ < lo) or (hi is not None and number_ > hi):
        raise BadInput('Zahl ausserhalb des erlaubten Bereichs')
    return number_


def parse_day(value):
    """Datum JJJJ-MM-TT aus einer Eingabe. Kein Text (Zahl, Liste, leer) oder unmoegliches Datum -> BadInput (ist ein ValueError: bestehende
    `except ValueError` fangen es weiter ab; sonst macht core/input_guard.py daraus eine 400-Antwort). Vorher: `strptime(None, ...)` -> TypeError -> 500."""
    from datetime import datetime
    if not isinstance(value, str):
        raise BadInput('Datum als Text JJJJ-MM-TT erwartet')
    try:
        return datetime.strptime(value.strip(), '%Y-%m-%d').date()
    except ValueError as exc:
        raise BadInput('Datum bitte als JJJJ-MM-TT') from exc


def record_id(value):
    """Datensatz-Nummer aus einer Eingabe: ganze Zahl oder Text aus ASCII-Ziffern ("12" aus der Adresszeile geht auch, so schickt es der Client).
    Alles andere (bool, Bruch, Liste, "1e3", " 5", leer) -> None. So rutscht kein bool als 1 durch, und ein Client mit Text-ID bekommt kein falsches 404."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 < value <= 2 ** 31 - 1 else None
    if isinstance(value, str) and value.isascii() and value.isdigit() and len(value) <= 10:
        return record_id(int(value))
    return None

