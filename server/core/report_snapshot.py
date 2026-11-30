"""Snapshot einer Meldung: was die meldende Person in dem Moment gesehen hat (2026-10-20, Vorbild Kleinanzeigen/eBay-
Sicherheitsteam). Bleibt erhalten, auch wenn Profil/Anzeige spaeter geaendert oder geloescht wird. Ohne E-Mail/Telefon
(die sieht die Moderation bei Bedarf im Konto). Gespeichert verschluesselt (Report.snapshot).

Vorher: flach gespeichert, die Oberflaeche erwartete aber person/equipment/rental -> es wurde nie etwas angezeigt;
Anzeige mit Preis -> Absturz (price_daily gibt es nicht); Ausleihe mit Weltzeit-Datum -> Absturz."""
from core.rental_flow import label, local_day, today_local
from models import Equipment, EquipmentImage, EquipmentOwner, EquipmentPrice, RentalAgreement, User


def _person(kind, pid):
    p = (EquipmentOwner if kind == 'owner' else User).query.get(pid) if pid else None
    if not p:
        return None
    return {'type': kind, 'id': p.id, 'firstName': p.firstName, 'lastName': p.lastName, 'profession': p.profession,
            'bio': p.bio, 'profileImage': p.profileImage, 'city': p.city}


def person_snapshot(kind, pid):
    data = _person(kind, pid)
    return ({'person': data}, None) if data else (None, 'Person nicht gefunden')


def equipment_snapshot(eid):
    eq = Equipment.query.get(eid) if eid else None
    if not eq:
        return None, 'Anzeige nicht gefunden'
    price = EquipmentPrice.query.filter_by(equipment_id=eq.id).first()
    images = [i.imageURL for i in EquipmentImage.query.filter_by(equipment_id=eq.id).limit(6).all() if i.imageURL]
    owner = _person('owner', eq.owner_id) or {}
    return {'equipment': {
        'id': eq.id, 'name': eq.name, 'make': eq.make, 'model': eq.model, 'type': eq.type, 'listing_type': eq.listing_type,
        'intent': eq.intent, 'description': eq.description, 'equipment_image': eq.equipment_image,
        'images': [u for u in images if u != eq.equipment_image], 'city': eq.city,
        'daily_rate': price.daily_rate if price else None,
        'owner': {k: owner.get(k) for k in ('type', 'id', 'firstName', 'lastName')} if owner else None,
    }}, None


def rental_snapshot(aid, reporter_keys):
    """Nur Beteiligte duerfen eine Ausleihe melden; bis 14 Tage nach dem Ende (Berliner Tage)."""
    ag = RentalAgreement.query.get(aid) if aid else None
    if not ag:
        return None, 'Ausleihe nicht gefunden'
    from core.collaborators import person_keys
    parties = person_keys('user', ag.user_id) | person_keys('owner', ag.owner_id)
    if not (reporter_keys & parties):
        return None, 'Nur Beteiligte können eine Ausleihe melden'
    end = local_day(ag.rental_end_date)
    if end and (today_local() - end).days > 14:
        return None, 'Meldezeitraum abgelaufen (max. 14 Tage nach Ende)'
    eq = ag.cart_item.equipment if ag.cart_item else None
    renter, owner = _person('user', ag.user_id) or {}, _person('owner', ag.owner_id) or {}
    pick = ('type', 'id', 'firstName', 'lastName')
    return {'rental': {
        'id': ag.id, 'label': label(ag), 'status': ag.agreement_status,
        'start': local_day(ag.rental_start_date).isoformat() if local_day(ag.rental_start_date) else None,
        'end': end.isoformat() if end else None,
        'equipment': {'id': eq.id, 'name': eq.name} if eq else None,
        'renter': {k: renter.get(k) for k in pick} if renter else None,
        'owner': {k: owner.get(k) for k in pick} if owner else None,
        'handed_over_at': ag.handed_over_at.isoformat() + 'Z' if ag.handed_over_at else None,
        'returned': bool(ag.user_return_confirmed and ag.owner_return_confirmed),
    }}, None


def project_snapshot(pid, viewer_id, viewer_role):
    from core.project_access import project_access
    from models import Project
    p = Project.query.get(pid) if pid else None
    if not p or project_access(p, viewer_id, viewer_role) is None:
        return None, None, 'Projekt nicht gefunden'
    creator = ('owner', p.owner_id) if p.owner_id else ('user', p.user_id)
    return {'project': {'id': p.id, 'title': p.title, 'tagline': p.tagline, 'description': p.description, 'genre': p.genre,
                        'cover_image': p.cover_image, 'result_video_url': p.result_video_url, 'result_description': p.result_description,
                        'creator': _person(*creator)}}, creator, None


def review_snapshot(rid):
    from models import Review
    r = Review.query.get(rid) if rid else None
    if not r:
        return None, None, 'Bewertung nicht gefunden'
    author = ('owner', r.owner_id) if r.reviewer_type == 'owner' else ('user', r.user_id)
    about = ('user', r.user_id) if r.reviewer_type == 'owner' else ('owner', r.owner_id)
    ag = RentalAgreement.query.get(r.agreement_id) if r.agreement_id else None
    return {'review': {'id': r.id, 'stars': r.review_stars, 'comment': r.review_comment, 'author': _person(*author),
                       'about': _person(*about), 'rental': label(ag) if ag else None}}, author, None


def place_review_snapshot(rid):
    from models import LocationReview
    r = LocationReview.query.get(rid) if rid else None
    if not r:
        return None, None, 'Ortsbericht nicht gefunden'
    eq = Equipment.query.get(r.equipment_id)
    author = (r.reviewer_type, r.reviewer_id)
    return {'place_review': {'id': r.id, 'notes': r.notes, 'still_exists': r.still_exists, 'shooting_allowed': r.shooting_allowed,
                             'author': _person(*author), 'place': {'id': eq.id, 'name': eq.name} if eq else None}}, author, None
