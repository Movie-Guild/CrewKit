"""Pruefung der Anzeigen-Felder (2026-10-21, GESAMTPRUEFUNG F56) -- EINE Regel fuer Anlegen (POST /equipment) und
Bearbeiten (PATCH /equipment/<id>).

Vorher: Anlegen las Pflichtfelder mit data['name'] (fehlte eins -> Absturz 500), speicherte die Anzeige VOR der Pruefung
der Anzahl (falsche Anzahl -> halbe Anzeige ohne Bestand) und Bearbeiten nahm jeden Wert an (Art "quatsch",
20 000 Zeichen Name, PLZ "ABC", Zustand "Z"). Preise liessen sich negativ oder als NaN speichern.
"""
import math
import re
from datetime import date

LISTING_TYPES = ('equipment', 'studio', 'location')
GRADES = ('A+', 'A', 'B', 'C', 'D')
# Alte Anzeigen (EquipMe/Testdaten) haben englische Werte -- beim Speichern umschreiben statt ablehnen
LEGACY_GRADES = {'new': 'A+', 'like_new': 'A', 'good': 'B', 'fair': 'C', 'poor': 'D'}
AVAILABILITY = ('yes', 'no')
AVAILABILITY_TYPES = ('freely_rentable', 'with_owner')
WHO_MAY_REQUEST = ('all', 'verified', 'known')   # core/request_gate.py
TEXT ={'name': 120, 'type': 60, 'sub_type': 80, 'make': 80, 'model': 80, 'description': 5000, 'country': 60,
        'state': 60, 'city': 80, 'address': 120, 'address_line_2': 120, 'delivery': 200, 'serial_number': 120}
REQUIRED_ON_CREATE = {'name': 'Bitte gib einen Namen ein', 'type': 'Bitte wähle eine Kategorie',
                      'city': 'Bitte gib eine Stadt ein', 'postal_code': 'Bitte gib eine PLZ ein'}
PLZ_RE = re.compile(r'^\d{5}$', re.ASCII)   # nur 0-9 (\d allein nimmt auch arabische Ziffern)
MAX_QUANTITY = 999
MAX_RATE_EUR = 100_000
MAX_PURCHASE_EUR = 1_000_000


def _number(value, label, lo, hi, integer=False):
    if value in (None, ''):
        return None, None
    try:
        number = int(value) if integer and not isinstance(value, float) else float(value)
    except (TypeError, ValueError):
        return None, f'{label}: bitte eine Zahl'
    if isinstance(value, bool) or (isinstance(number, float) and not math.isfinite(number)) or not lo <= number <= hi:
        return None, f'{label}: zwischen {lo} und {hi}'
    return (int(number) if integer else number), None


def clean_listing(data, *, create, current_listing_type=None):
    """-> (felder, fehlertext). Nur Felder, die in data stehen (beim Anlegen zusaetzlich Pflichtfelder).
    Texte gekuerzt auf ihre Grenze, Auswahlfelder nur aus der Liste."""
    out = {}
    if create:
        for key, message in REQUIRED_ON_CREATE.items():
            if not str(data.get(key) or '').strip():
                return None, message
    for key, limit in TEXT.items():
        if key in data:
            value = data.get(key)
            if key == 'delivery' and isinstance(value, bool):
                value = 'True' if value else 'False'
            if value is not None and (isinstance(value, bool) or not isinstance(value, (str, int, float))):
                return None, f'Ungültiger Wert für {key}'
            if value is None:
                text = ''
            elif key == 'description':
                text = str(value).strip()          # Absaetze bleiben
            else:
                text = ' '.join(str(value).split())
            if key == 'name' and not text:
                return None, REQUIRED_ON_CREATE['name']
            if len(text) > limit:
                return None, f'{key}: höchstens {limit} Zeichen'
            out[key] = text
    if 'postal_code' in data:
        plz = str(data.get('postal_code') or '').strip()
        if not PLZ_RE.match(plz):
            return None, 'Bitte eine fünfstellige PLZ angeben'
        out['postal_code'] = plz
    if 'listing_type' in data or create:
        listing_type = data.get('listing_type') or 'equipment'
        if listing_type not in LISTING_TYPES:
            return None, 'Ungültige Art der Anzeige'
        if current_listing_type and listing_type != current_listing_type:
            # Equipment <-> Drehort/Studio haben verschiedene Felder (Bestand, Ort-Angaben) -- lieber neu anlegen
            return None, 'Die Art der Anzeige lässt sich nicht ändern. Leg bitte eine neue Anzeige an.'
        out['listing_type'] = listing_type
    if isinstance(data.get('condition_grade'), str) and data.get('condition_grade') in LEGACY_GRADES:   # Liste/Objekt: nicht hashbar -> TypeError (2026-11-04)
        data = {**data, 'condition_grade': LEGACY_GRADES[data['condition_grade']]}
    for key, allowed, message in (('condition_grade', GRADES, 'Ungültiger Zustand'),
                                  ('availability', AVAILABILITY, 'Ungültige Verfügbarkeit'),
                                  ('availability_type', AVAILABILITY_TYPES, 'Ungültiger Verleih-Typ'),
                                  ('who_may_request', WHO_MAY_REQUEST, 'Ungültige Angabe, wer anfragen darf')):
        if key in data and data.get(key) not in (None, ''):
            if not isinstance(data.get(key), str) or data.get(key) not in allowed:
                return None, message
            out[key] = data.get(key)
    if 'purchase_price' in data:
        out['purchase_price'], error = _number(data.get('purchase_price'), 'Kaufpreis', 0, MAX_PURCHASE_EUR)
        if error:
            return None, error
    if 'purchase_year' in data:
        out['purchase_year'], error = _number(data.get('purchase_year'), 'Kaufjahr', 1950, date.today().year + 1, integer=True)
        if error:
            return None, error
    return out, None


def clean_quantities(data, *, create, previous_total=None, previous_available=None):
    """-> (gesamt, verfuegbar, fehlertext). Fehlende Werte = bisheriger Wert (Bearbeiten) bzw. 1 (Anlegen)."""
    total, error = _number(data.get('totalQuantity'), 'Gesamtanzahl', 1, MAX_QUANTITY, integer=True)
    if error:
        return None, None, error
    available, error = _number(data.get('availableQuantity'), 'Verfügbar', 0, MAX_QUANTITY, integer=True)
    if error:
        return None, None, error
    total = total if total is not None else (previous_total if not create and previous_total is not None else 1)
    available = available if available is not None else (previous_available if not create and previous_available is not None else total)
    # mehr verfuegbar als insgesamt: Gesamt anheben (so verhielt es sich schon immer)
    return max(total, available), available, None


def clean_rates(data, *, require_all=False):
    """Mietpreise in Euro -> {feld: cent}. 0 = kostenlos. -> (werte, fehlertext)"""
    out = {}
    for key, label in (('hourly_rate', 'Preis pro Stunde'), ('daily_rate', 'Preis pro Tag'),
                       ('weekly_rate', 'Preis pro Woche'), ('promo_rate', 'Aktionspreis')):
        if data.get(key) in (None, ''):
            if require_all:
                out[key] = 0
            continue
        euros, error = _number(data.get(key), label, 0, MAX_RATE_EUR)
        if error:
            return None, error
        out[key] = round(euros * 100)
    return out, None
