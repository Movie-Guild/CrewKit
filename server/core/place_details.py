"""Angaben fuer Drehorte und Studios (2026-10-06).

Fuer Orte passen Hersteller, Modell, Stueckzahl, Kaufpreis und Zustand nicht. Stattdessen
diese Angaben (gespeichert als JSON in Equipment.place_details). Jedes Feld ist optional.
Datenschutz: Bei Orten von Privatpersonen ist die genaue Adresse NICHT oeffentlich
(address_public=False); sichtbar sind Ort und PLZ, die Adresse sieht man in der Ausleihe.
"""
import json

YES_NO = (True, False)
CHOICES = {
    'setting': ('innen', 'außen', 'beides'),
    'power': ('kein Strom', 'Haushaltsstrom', 'Starkstrom (CEE)'),
    'noise': ('ruhig', 'mittel', 'laut'),
    'permit': ('nicht nötig', 'nicht nötig (Bedingungen beachten)', 'liegt vor', 'muss beantragt werden'),
}
NUMBERS = {'size_m2': (1, 100000), 'max_people': (1, 1000), 'ceiling_height_m': (1, 50), 'parking_spots': (0, 500)}
FLAGS = ('vehicle_access', 'accessible', 'toilet', 'green_room', 'blackout', 'daylight', 'address_public')
# permit_rules: was OHNE Genehmigung erlaubt ist; sources: Quellen (eine pro Zeile, https-Links
# werden verlinkt); photo_credit: Bildnachweis (Community-Drehorte, 2026-10-06)
TEXTS = {'opening_hours': 120, 'house_rules': 1000, 'cyclorama': 120, 'lighting_included': 300,
         'permit_rules': 1500, 'sources': 1500, 'photo_credit': 300,
         'crew_pricing': 300}   # Preis nach Crew-Groesse/Stunden (Vorbild Giggster/Peerspace)
STUDIO_ONLY = ('ceiling_height_m', 'cyclorama', 'blackout', 'lighting_included')
PLACE_TYPES = ('location', 'studio')


def is_place_type(listing_type):
    return listing_type in PLACE_TYPES


def validate(listing_type, raw):
    """(dict, fehlertext). Unbekannte Felder werden verworfen."""
    if raw in (None, ''):
        return {}, None
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return None, 'Ungültige Angaben zum Ort'
    if not isinstance(raw, dict):
        return None, 'Ungültige Angaben zum Ort'
    out = {}
    for key, allowed in CHOICES.items():
        if raw.get(key) not in (None, ''):
            if raw[key] not in allowed:
                return None, f'Ungültiger Wert für {key}'
            out[key] = raw[key]
    for key, (lo, hi) in NUMBERS.items():
        if raw.get(key) not in (None, ''):
            try:
                value = float(raw[key])
            except (TypeError, ValueError):
                return None, f'{key}: bitte eine Zahl'
            if not lo <= value <= hi:
                return None, f'{key}: zwischen {lo} und {hi}'
            out[key] = int(value) if key != 'ceiling_height_m' else round(value, 1)
    for key in FLAGS:
        if key in raw and raw[key] is not None:
            out[key] = bool(raw[key])
    for key, limit in TEXTS.items():
        if raw.get(key):
            out[key] = str(raw[key]).strip()[:limit]
    if listing_type != 'studio':
        for key in STUDIO_ONLY:
            out.pop(key, None)
    if listing_type == 'studio':
        out['setting'] = 'innen'
    return out, None


def parse(text):
    if not text:
        return {}
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def public_view(item, can_see_address, owner_public=False):
    """Antwort-Dict einer Anzeige fuer Besucher:innen anpassen: place_details als Objekt,
    dazu EINE Regel fuer Karte und Adresse bei allen Anzeigen (2026-10-07):

    - Community-Drehort: immer genauer Pin, Adresse oeffentlich.
    - Drehort/Studio: Pin, wenn die Adresse oeffentlich ist (address_public), sonst Bereich.
    - Equipment/Gesuch: Pin, wenn der/die Anbieter:in "Exakte Position oeffentlich zeigen" an hat
      (owner_public), sonst Bereich. Bei "Bereich" steht auch im Text keine Strasse --
      vorher zeigte die Karte einen Kreis, der Text aber die genaue Strasse.
    - Wer die Anzeige verwaltet (can_see_address), sieht die Adresse immer. map_mode zeigt
      trotzdem, was andere sehen.
    """
    details = item.get('place_details')
    details = details if isinstance(details, dict) else parse(details)
    item['place_details'] = details or None
    if item.get('is_community_owned'):
        public = True
    elif is_place_type(item.get('listing_type')):
        public = bool(details.get('address_public'))
    else:
        public = bool(owner_public)
    item['map_mode'] = 'pin' if public else 'area'
    if not public:
        item['latitude'] = None
        item['longitude'] = None
        if not can_see_address:
            item['address'] = None
            item['address_line_2'] = None
            item['address_hidden'] = True
    return item


def owner_public_map(owner_ids):
    """{owner_id: genauer Standort fuer alle sichtbar?} mit wenigen Abfragen (fuer Listen).

    Die Einstellung kommt von dort, wo die Person/Institution sie wirklich setzt (Fund 2026-10-21):
    - Anbieter-Konto einer Institution: Einstellung der Institution (core/orgs.location_mode == 'public').
    - Shadow-Owner (Anbieter-Konto eines Nutzerkontos, gleiche E-Mail): Einstellung im Nutzerprofil.
      Vorher stand am Shadow-Owner fest True (routes/users.py UserBecomeOwner) -- Eingeloggte sahen
      Strasse und genauen Pin jeder Nutzer-Anzeige, auch wenn die Person "Exakte Position" aus hatte.
    - Sonst: Einstellung des Anbieter-Kontos."""
    from config import db
    from core.orgs import location_mode
    from models import EquipmentOwner, Organization, User
    ids = {i for i in owner_ids if i}
    if not ids:
        return {}
    rows = (db.session.query(EquipmentOwner.id, EquipmentOwner.location_public, EquipmentOwner.email_hash)
            .filter(EquipmentOwner.id.in_(ids)).all())
    out = {oid: bool(flag) for oid, flag, _h in rows}
    by_hash = {h: oid for oid, _f, h in rows if h}
    if by_hash:
        for h, flag in db.session.query(User.email_hash, User.location_public).filter(User.email_hash.in_(list(by_hash))).all():
            out[by_hash[h]] = bool(flag)
    for org in Organization.query.filter(Organization.owner_account_id.in_(ids)).all():
        out[org.owner_account_id] = location_mode(org) == 'public'
    return out


def owner_location_public(owner_id):
    return owner_public_map([owner_id]).get(owner_id, False) if owner_id else False
