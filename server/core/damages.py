"""Dokumentierte Schaeden an Anzeigen (2026-10-06, Vorbild MILES "Vorschaeden").

Ziel: lueckenlose, klare Dokumentation, damit es bei Ausleihen keinen Streit gibt, ob ein
Schaden schon vorher da war.

Regeln:
  - Jeder Eintrag hat Fotos (mind. 1 Nahaufnahme, besser auch eine Gesamtansicht mit
    Seriennummer), Art, Stelle, Schwere und "was geht nicht". Zeitstempel setzt der Server.
  - Quellen: 'listing' (Anbieter:in beim Einstellen oder spaeter), 'handover' (Mieter:in meldet
    einen Vorschaden bis UEBERGABE + REPORT_WINDOW_MIN -> Status 'pending', Anbieter:in bestaetigt
    oder bestreitet), 'claim' (aus einem von der Moderation bestaetigten Schadensfall), 'admin'.
  - Waehrend ein Stueck uebergeben und noch nicht zurueck ist, kann die Anbieter:in Eintraege
    weder aendern noch als behoben markieren (keine Beweise waehrend der Ausleihe aendern).
  - "Behoben" entfernt den Eintrag aus der Liste der bekannten Schaeden. Er bleibt aber im
    Verlauf ("behobene Schaeden") sichtbar. Loeschen nur 30 Minuten nach dem Anlegen (Tippfehler)
    oder durch die Moderation.
"""
import json
from datetime import datetime, timedelta

from core.inputs import clean_text
from core.timefmt import utc_iso
from core.uploads import is_own_image_url

KINDS = {'kratzer': 'Kratzer', 'delle': 'Delle/Beule', 'riss': 'Riss/Bruch', 'funktion': 'Funktionsfehler',
         'fehlt': 'Teil fehlt', 'verschmutzung': 'Verschmutzung/Flecken', 'sonstiges': 'Sonstiges'}
SEVERITY = {'optisch': 'Nur optisch – Funktion nicht betroffen', 'leicht': 'Funktion leicht eingeschränkt',
            'stark': 'Funktion stark eingeschränkt'}
SOURCE_TEXT = {'listing': 'von der Anbieter:in dokumentiert', 'handover': 'bei der Übergabe von der Mieter:in gemeldet',
               'claim': 'aus einem bestätigten Schadensfall', 'admin': 'von der Moderation dokumentiert'}
STATUS_TEXT = {'active': 'bekannt', 'pending': 'gemeldet, wartet auf Bestätigung', 'disputed': 'bestritten – Moderation prüft',
               'repaired': 'behoben'}
PHOTO_KINDS = ('closeup', 'overview')
MAX_PHOTOS = 6
REPORT_WINDOW_MIN = 60
DELETE_WINDOW_MIN = 30
OPEN_STATUSES = ('active', 'pending', 'disputed')


def _json_list(raw):
    try:
        data = json.loads(raw or '[]')
        return data if isinstance(data, list) else []
    except ValueError:
        return []


# Nur eigene Uploads (core/uploads.py is_own_image_url) -- bis 2026-10-16 war hier auch jede
# https://-Adresse erlaubt (fremdes Bild = IP-Adressen der Betrachter an Dritte).
def photo_ok(url):
    return bool(url) and is_own_image_url(url)


def history_add(damage, by, what):
    items = _json_list(damage.history)
    items.append({'at': utc_iso(datetime.utcnow()), 'by': by, 'what': what})
    damage.history = json.dumps(items[-50:], ensure_ascii=False)


def validate(data, *, partial=False, known_urls=()):
    """(dict, fehlertext). partial=True fuer Aenderungen (nur mitgeschickte Felder).
    known_urls: schon gespeicherte Fotos -- bleiben erlaubt, auch wenn sie alt und fremd sind."""
    out = {}

    def text(key, lo, hi, label, required=False):
        if key not in data and partial:
            return None
        value = clean_text(data.get(key))
        if required and len(value) < lo:
            return f'{label}: bitte mindestens {lo} Zeichen'
        out[key] = value[:hi] or None
        return None

    for args in (('title', 3, 120, 'Kurzbeschreibung', True), ('part', 0, 80, 'Stelle'),
                 ('usage_note', 0, 300, 'Was geht nicht'), ('description', 0, 1000, 'Beschreibung'),
                 ('unit', 0, 80, 'Welches Stück')):
        error = text(*args)
        if error:
            return None, error
    for key, allowed, label in (('kind', KINDS, 'Art'), ('severity', SEVERITY, 'Schwere')):
        if key in data or not partial:
            if data.get(key) not in allowed:
                return None, f'Bitte wähle: {label}'
            out[key] = data[key]
    severity = out.get('severity')
    if severity in ('leicht', 'stark') and 'usage_note' in out and not out.get('usage_note'):
        return None, 'Bitte schreib kurz, was nicht geht oder worauf man achten muss'
    if 'photos' in data or not partial:
        photos = data.get('photos') or []
        if not isinstance(photos, list) or not 1 <= len(photos) <= MAX_PHOTOS:
            return None, f'Bitte füge 1 bis {MAX_PHOTOS} Fotos hinzu (mindestens eine Nahaufnahme)'
        clean = []
        for p in photos:
            url = (p.get('url') if isinstance(p, dict) else p) or ''
            if not photo_ok(url) and url not in known_urls:
                return None, 'Ungültiges Foto – bitte über „Foto hochladen“ hinzufügen'
            kind = p.get('kind') if isinstance(p, dict) and p.get('kind') in PHOTO_KINDS else 'closeup'
            clean.append({'url': url[:300], 'kind': kind})
        out['photos'] = json.dumps(clean)
    return out, None


def in_active_rental(equipment_id):
    """Ist ein Stueck dieser Anzeige gerade uebergeben und noch nicht zurueck?"""
    from models import CartItem, RentalAgreement
    return RentalAgreement.query.join(CartItem, RentalAgreement.cart_item_id == CartItem.id).filter(
        CartItem.equipment_id == equipment_id, RentalAgreement.agreement_status == 'active',
        RentalAgreement.handed_over_at.isnot(None)).first() is not None


def serialize(d, agreement=None):
    out = {
        'id': d.id, 'equipment_id': d.equipment_id, 'agreement_id': d.agreement_id, 'title': d.title,
        'part': d.part, 'kind': d.kind, 'kind_text': KINDS.get(d.kind, d.kind), 'severity': d.severity,
        'severity_text': SEVERITY.get(d.severity, d.severity), 'usage_note': d.usage_note,
        'description': d.description, 'unit': d.unit, 'photos': _json_list(d.photos), 'source': d.source,
        'source_text': SOURCE_TEXT.get(d.source, d.source), 'status': d.status,
        'status_text': STATUS_TEXT.get(d.status, d.status), 'reported_by_type': d.reported_by_type,
        'created_at': utc_iso(d.created_at), 'confirmed_at': utc_iso(d.confirmed_at),
        'repaired_at': utc_iso(d.repaired_at), 'repaired_note': d.repaired_note, 'repair_photo': d.repair_photo,
        'history': _json_list(d.history),
        'deletable_until': utc_iso(d.created_at + timedelta(minutes=DELETE_WINDOW_MIN)) if d.created_at else None,
    }
    if agreement is not None:
        handed = agreement.handed_over_at
        out['before_handover'] = bool(handed is None or d.created_at <= handed + timedelta(minutes=REPORT_WINDOW_MIN))
        out['new_since_request'] = bool(agreement.created_at and d.created_at > agreement.created_at)
    return out


def grouped(equipment_id, agreement=None):
    from models import EquipmentDamage
    rows = EquipmentDamage.query.filter_by(equipment_id=equipment_id).order_by(EquipmentDamage.created_at.desc()).all()
    out = {'active': [], 'pending': [], 'disputed': [], 'repaired': []}
    for d in rows:
        out.setdefault(d.status, []).append(serialize(d, agreement))
    out['open_count'] = len(out['active']) + len(out['pending']) + len(out['disputed'])
    return out


def open_counts(equipment_ids):
    """{equipment_id: Zahl offener Eintraege} fuer Listen (eine Abfrage)."""
    from sqlalchemy import func
    from config import db
    from models import EquipmentDamage
    if not equipment_ids:
        return {}
    rows = (db.session.query(EquipmentDamage.equipment_id, func.count(EquipmentDamage.id))
            .filter(EquipmentDamage.equipment_id.in_(list(equipment_ids)), EquipmentDamage.status.in_(OPEN_STATUSES))
            .group_by(EquipmentDamage.equipment_id).all())
    return {eid: n for eid, n in rows}


def create_from_claim(claim):
    """Bestaetigter Schadensfall -> offizieller Eintrag bei der Anzeige (Fotos aus der Meldung)."""
    from config import db
    from models import EquipmentDamage
    agreement = claim.agreement
    equipment = agreement.cart_item.equipment if agreement and agreement.cart_item else None
    if not equipment or EquipmentDamage.query.filter_by(claim_id=claim.id).first():
        return None
    photos = [{'url': p.url, 'kind': 'closeup'} for p in (claim.photos or []) if p.url][:MAX_PHOTOS]
    now = datetime.utcnow()
    damage = EquipmentDamage(
        equipment_id=equipment.id, agreement_id=agreement.id, claim_id=claim.id,
        title=((claim.description or '').strip()[:80] or 'Schaden aus Schadensfall'),
        kind='sonstiges', severity='leicht', usage_note='Aus einem Schadensfall. Details in der Beschreibung.',
        description=claim.description, photos=json.dumps(photos), source='claim', reported_by_type='admin',
        status='active', created_at=now, confirmed_at=now)
    history_add(damage, 'admin', 'aus bestätigtem Schadensfall angelegt')
    db.session.add(damage)
    return damage
