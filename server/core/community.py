"""Community-Drehorte pflegen wie bei Wikipedia + Wanderpokale (2026-10-06).

Bearbeiten:
  - Community-Orte (Equipment.is_community_owned) duerfen nur Admins und Personen mit hohem
    Community-Score direkt bearbeiten (TRUSTED_SCORE). Auch die Person, die den Ort
    uebergeben hat, verliert das Recht -- ausser sie hat selbst genug Punkte.
  - Alle anderen Mitglieder schlagen Aenderungen vor (CommunityEdit). Vertrauenswuerdige
    Personen nehmen sie an, lehnen ab oder aendern sie vorher ab. Den eigenen Vorschlag
    darf niemand selbst annehmen.
  - Loeschen eines Community-Orts: nur Admins.

Community-Score (live berechnet, ueber beide Konten einer Person):
  10 je geteiltem Drehort, 5 je angenommenem Vorschlag, 3 je geprueftem Vorschlag,
  2 je Ortsbericht (LocationReview).

Wanderpokale: siehe refresh_traveling().
"""
import json
from datetime import datetime, timedelta

from config import db
from core.collaborators import canonical_key, person_keys
from core.place_details import validate as validate_place

TRUSTED_SCORE = 50
POINTS = {'places': 10, 'edits_accepted': 5, 'reviews_done': 3, 'location_reports': 2}
LOCATION_REPORTS_MAX = 10
# Abzug fuer schlechte Beitraege (2026-10-06, Wunsch: "schonend"):
#  - abgelehnte Vorschlaege: die ersten FREE_REJECTS zaehlen nicht (Lernphase), danach je -2
#  - eigener Drehort, den mind. 2 Ortsberichte UND die Mehrheit als "gibt es nicht mehr" oder
#    "Drehen nicht erlaubt" melden: je -3
#  - von der Moderation bestaetigte Meldung gegen einen eigenen Drehort: je -10
#  Der Score faellt nie unter 0.
PENALTY = {'rejected': 2, 'bad_places': 3, 'upheld_reports': 10}
FREE_REJECTS = 2
TEXT_FIELDS = {'name': (3, 120), 'description': (0, 3000), 'address': (0, 200), 'city': (0, 80),
               'postal_code': (0, 10), 'state': (0, 80)}
MAX_NEW_IMAGES = 4


def _ids(keys):
    return [i for t, i in keys if t == 'user'], [i for t, i in keys if t == 'owner']


def community_score(keys):
    from models import CommunityEdit, Equipment, LocationReview
    uids, oids = _ids(keys)
    # Nur aktive, nicht von der Moderation entfernte Drehorte (2026-10-21: vorher zaehlten auch deaktivierte) -- und nur
    # GETEILTE, also von Admins als Community-Drehort freigegebene (2026-10-27, B10): vorher zaehlte jede eigene Drehort-
    # Anzeige 10 Punkte; 5 schnell angelegte Anzeigen machten "vertrauenswuerdig" = fremde Community-Orte direkt bearbeiten.
    places = Equipment.query.filter(Equipment.owner_id.in_(oids), Equipment.listing_type == 'location',
                                    Equipment.is_community_owned.is_(True),
                                    Equipment.is_active.is_(True), Equipment.moderation_hidden_at.is_(None)).count() if oids else 0

    def by(model, type_col, id_col, *extra):
        conds = []
        if uids:
            conds.append(db.and_(type_col == 'user', id_col.in_(uids)))
        if oids:
            conds.append(db.and_(type_col == 'owner', id_col.in_(oids)))
        if not conds:
            return 0
        return model.query.filter(db.or_(*conds), *extra).count()

    edits_accepted = by(CommunityEdit, CommunityEdit.proposer_type, CommunityEdit.proposer_id,
                        CommunityEdit.status.in_(('accepted', 'modified')))
    reviews_done = by(CommunityEdit, CommunityEdit.reviewer_type, CommunityEdit.reviewer_id)
    # Ortsberichte zaehlen hoechstens LOCATION_REPORTS_MAX mal (2026-10-21): sonst liesse sich Vertrauen erklicken
    location_reports = min(by(LocationReview, LocationReview.reviewer_type, LocationReview.reviewer_id), LOCATION_REPORTS_MAX)
    parts = {'places': places, 'edits_accepted': edits_accepted, 'reviews_done': reviews_done,
             'location_reports': location_reports}
    gained = sum(POINTS[k] * v for k, v in parts.items())

    from models import Report
    rejected = by(CommunityEdit, CommunityEdit.proposer_type, CommunityEdit.proposer_id, CommunityEdit.status == 'rejected')
    own_places = [e.id for e in Equipment.query.filter(Equipment.owner_id.in_(oids), Equipment.listing_type == 'location').all()] if oids else []
    bad_places = 0
    for eid in own_places:
        reviews = LocationReview.query.filter_by(equipment_id=eid).all()
        negative = sum(1 for r in reviews if r.still_exists is False or r.shooting_allowed is False)
        if negative >= 2 and negative * 2 > len(reviews):
            bad_places += 1
    upheld = Report.query.filter(Report.reported_equipment_id.in_(own_places),
                                 Report.decision.in_(('content_removed', 'warning'))).count() if own_places else 0
    penalties = {'rejected': max(0, rejected - FREE_REJECTS), 'bad_places': bad_places, 'upheld_reports': upheld}
    minus = sum(PENALTY[k] * v for k, v in penalties.items())
    score = max(0, gained - minus)
    return {**parts, 'rejected': rejected, 'penalties': penalties, 'points_gained': gained, 'points_lost': minus,
            'score': score, 'trusted_score': TRUSTED_SCORE, 'trusted': score >= TRUSTED_SCORE}


def is_trusted(identity):
    if identity.get('role') == 'admin':
        return True
    if identity.get('role') not in ('user', 'owner'):
        return False
    return community_score(person_keys(identity.get('role'), identity.get('id')))['trusted']


def validate_changes(equipment, raw):
    """(changes, fehlertext). Erlaubt: Textfelder, place_details (zusammengefuehrt + geprueft),
    add_images (neue Fotos). Unveraenderte Felder fallen weg."""
    if not isinstance(raw, dict):
        return None, 'Ungültige Änderungen'
    out = {}
    for key, (lo, hi) in TEXT_FIELDS.items():
        if key in raw and raw[key] is not None:
            value = str(raw[key]).strip()
            if len(value) < lo or len(value) > hi:
                return None, f'{key}: {lo} bis {hi} Zeichen'
            if value != (getattr(equipment, key) or ''):
                out[key] = value
    if isinstance(raw.get('place_details'), dict):
        try:
            current = json.loads(equipment.place_details or '{}')
        except ValueError:
            current = {}
        merged = {**current, **raw['place_details']}
        details, error = validate_place(equipment.listing_type, merged)
        if error:
            return None, error
        if details != current:
            out['place_details'] = details
    images = raw.get('add_images') or []
    if images:
        from core.damages import photo_ok
        if not isinstance(images, list) or len(images) > MAX_NEW_IMAGES or not all(isinstance(u, str) and photo_ok(u) for u in images):
            return None, f'Bis zu {MAX_NEW_IMAGES} gültige Fotos'
        out['add_images'] = images
    if not out:
        return None, 'Keine Änderung erkannt'
    return out, None


def apply_changes(equipment, changes):
    from models import EquipmentImage
    for key in TEXT_FIELDS:
        if key in changes:
            setattr(equipment, key, changes[key])
    # Neue Adresse: alte feste Koordinaten passen nicht mehr -- die Karte sucht die Adresse dann neu
    if any(k in changes for k in ('address', 'city', 'postal_code')):
        equipment.latitude = None
        equipment.longitude = None
    if 'place_details' in changes:
        equipment.place_details = json.dumps(changes['place_details'], ensure_ascii=False)
    for url in changes.get('add_images') or []:
        db.session.add(EquipmentImage(equipment_id=equipment.id, imageURL=url))
        if not equipment.equipment_image:
            equipment.equipment_image = url


def serialize_edit(edit, equipment=None):
    from core.rental_flow import _person_name
    from core.timefmt import utc_iso
    return {
        'id': edit.id, 'equipment_id': edit.equipment_id,
        'equipment_name': equipment.name if equipment else None,
        'proposer': {'type': edit.proposer_type, 'id': edit.proposer_id,
                     'name': _person_name(edit.proposer_type, edit.proposer_id)},
        'changes': json.loads(edit.changes or '{}'), 'note': edit.note, 'status': edit.status,
        'review_note': edit.review_note,
        'applied_changes': json.loads(edit.applied_changes) if edit.applied_changes else None,
        'created_at': utc_iso(edit.created_at), 'decided_at': utc_iso(edit.decided_at),
    }


# ----------------------------------------------------------------- Wanderpokale
# Ein Wanderpokal gehoert immer dem aktuellen Spitzenreiter. Neu berechnet hoechstens einmal
# pro STALE_HOURS (beim Abruf und nachts). Mindestwert MIN_SCORE, sonst kein Halter.
TRAVELING = {
    'person': {'name': 'Publikumsliebling', 'emoji': '🏆',
               'hint': 'Die Person mit den meisten „Gefällt mir“ in der Community. Der Pokal wandert weiter, sobald jemand mehr hat.'},
    'equipment': {'name': 'Equipment des Moments', 'emoji': '🎥',
                  'hint': 'Das beliebteste Equipment: „Gefällt mir“ + abgeschlossene Ausleihen der letzten 90 Tage (doppelt).'},
    'location': {'name': 'Drehort des Moments', 'emoji': '📍',
                 'hint': 'Der beliebteste Drehort: „Gefällt mir“, Ortsberichte der letzten 90 Tage (dreifach) und Aufrufe.'},
}
STALE_HOURS = 24
MIN_SCORE = 3
WINDOW_DAYS = 90


def opted_out_keys():
    """Personen (kanonische Schluessel), die nicht an oeffentlichen Auszeichnungen und Ranglisten teilnehmen wollen
    (Profil-Schalter awards_opt_out, 2026-10-28). Gilt auch fuer ihre Anzeigen (Equipment/Drehort des Moments)."""
    from models import EquipmentOwner, User
    keys = {canonical_key('user', u.id) for u in User.query.filter(User.awards_opt_out.is_(True)).all()}
    keys |= {canonical_key('owner', o.id) for o in EquipmentOwner.query.filter(EquipmentOwner.awards_opt_out.is_(True)).all()}
    return keys


def _leaders():
    """{kind: (holder_type, holder_id, score)} -- aktuelle Spitzenreiter."""
    from sqlalchemy import func
    from models import CartItem, Equipment, LocationReview, OwnerFavorite, RentalAgreement, UserFavorite
    since = datetime.utcnow() - timedelta(days=WINDOW_DAYS)
    out = {}

    persons = {}
    hidden = opted_out_keys()
    from core.system_accounts import system_kind_by_id
    for owner_id, n in db.session.query(UserFavorite.owner_id, func.count(UserFavorite.id)).filter(
            UserFavorite.owner_id.isnot(None)).group_by(UserFavorite.owner_id).all():
        if system_kind_by_id(owner_id):
            continue   # System-Konten (Community, Institutionen) sind keine Personen
        key = canonical_key('owner', owner_id)
        persons[key] = persons.get(key, 0) + n
    for user_id, n in db.session.query(OwnerFavorite.user_id, func.count(OwnerFavorite.id)).filter(
            OwnerFavorite.user_id.isnot(None)).group_by(OwnerFavorite.user_id).all():
        key = canonical_key('user', user_id)
        persons[key] = persons.get(key, 0) + n
    persons = {k: v for k, v in persons.items() if k not in hidden}
    if persons:
        (t, i), n = max(persons.items(), key=lambda kv: (kv[1], -kv[0][1]))
        out['person'] = (t, i, float(n))

    favs = dict(db.session.query(UserFavorite.equipment_id, func.count(UserFavorite.id)).filter(
        UserFavorite.equipment_id.isnot(None)).group_by(UserFavorite.equipment_id).all())
    loans = dict(db.session.query(CartItem.equipment_id, func.count(RentalAgreement.id))
                 .join(RentalAgreement, RentalAgreement.cart_item_id == CartItem.id)
                 .filter(RentalAgreement.agreement_status == 'completed', RentalAgreement.completed_at >= since)
                 .group_by(CartItem.equipment_id).all())
    reports = dict(db.session.query(LocationReview.equipment_id, func.count(LocationReview.id))
                   .filter(LocationReview.created_at >= since).group_by(LocationReview.equipment_id).all())
    best = {'equipment': None, 'location': None}
    # Nur oeffentliche Anzeigen (F59: interne Institutions-Anzeigen konnten "… des Moments" werden)
    for eq in Equipment.query.filter(Equipment.is_active.is_(True), Equipment.intent == 'offer',
                                     db.or_(Equipment.org_visibility.is_(None), Equipment.org_visibility != 'internal')).all():
        if eq.owner_id and canonical_key('owner', eq.owner_id) in hidden:
            continue
        if eq.listing_type == 'location':
            kind, score = 'location', favs.get(eq.id, 0) + 3 * reports.get(eq.id, 0) + (eq.view_count or 0) / 50.0
        elif eq.listing_type == 'equipment':
            kind, score = 'equipment', favs.get(eq.id, 0) + 2 * loans.get(eq.id, 0)
        else:
            continue
        if best[kind] is None or score > best[kind][2] or (score == best[kind][2] and eq.id < best[kind][1]):
            best[kind] = ('equipment', eq.id, float(score))
    out.update({k: v for k, v in best.items() if v})
    return out


def _inherited(badge):
    """Pokal einer Anzeige, die NACH der Vergabe eingestellt wurde = von einer geloeschten Anzeige mit derselben Nummer
    geerbt (SQLite vergibt Nummern neu, F59). Dann neu vergeben statt weiterzaehlen."""
    if badge.holder_type != 'equipment':
        return False
    from models import Equipment
    eq = Equipment.query.get(badge.holder_id)
    return bool(eq is None or (eq.listed_at and badge.since and eq.listed_at > badge.since))


def refresh_traveling(force=False, now=None):
    """Wanderpokale neu vergeben, falls veraltet. Gibt die aktuellen Halter zurueck."""
    from models import TravelingBadge
    now = now or datetime.utcnow()
    current = {b.kind: b for b in TravelingBadge.query.filter(TravelingBadge.ended_at.is_(None)).all()}
    fresh = current and all(b.updated_at and now - b.updated_at < timedelta(hours=STALE_HOURS) for b in current.values()) \
        and len(current) == len(TRAVELING)
    if fresh and not force:
        return current
    leaders = _leaders()
    for kind in TRAVELING:
        leader = leaders.get(kind)
        holder = current.get(kind)
        if not leader or leader[2] < MIN_SCORE:
            if holder:
                holder.updated_at = now
            continue
        if holder and (holder.holder_type, holder.holder_id) == leader[:2] and not _inherited(holder):
            holder.score, holder.updated_at = leader[2], now
            continue
        if holder:
            holder.ended_at = now
        new = TravelingBadge(kind=kind, holder_type=leader[0], holder_id=leader[1], score=leader[2], since=now, updated_at=now)
        db.session.add(new)
        current[kind] = new
    db.session.commit()
    return {k: b for k, b in current.items() if b.ended_at is None}


def traveling_for(holder_type, holder_id):
    """Wanderpokale, die diese Person (beide Konten) bzw. Anzeige gerade haelt."""
    from core.timefmt import utc_iso
    from models import TravelingBadge
    if holder_type == 'equipment':
        keys = {('equipment', holder_id)}
    else:
        keys = {canonical_key(holder_type, holder_id)}
    out = []
    eq = None
    if holder_type == 'equipment':
        from models import Equipment
        eq = Equipment.query.get(holder_id)
    for b in TravelingBadge.query.filter(TravelingBadge.ended_at.is_(None)).all():
        if eq is not None and eq.listed_at and b.since and eq.listed_at > b.since:
            continue   # Pokal aelter als die Anzeige: von einer geloeschten Anzeige mit derselben Nummer geerbt (F59)
        if (b.holder_type, b.holder_id) in keys:
            meta = TRAVELING.get(b.kind, {})
            out.append({'kind': b.kind, 'name': meta.get('name'), 'emoji': meta.get('emoji'), 'hint': meta.get('hint'),
                        'since': utc_iso(b.since), 'score': round(b.score, 1)})
    return out
