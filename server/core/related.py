""""Passt dazu / oft zusammen geliehen" auf der Detailseite (2026-10-20, Vorbild Amazon/ShareGrid): wer eine Kamera anfragt,
braucht meist Akkus, Objektiv, Stativ, Ton. Reihenfolge: wirklich zusammen angefragt (gleicher Anfrage-Korb) > gleiche:r
Anbieter:in (eine Abholung) > gleiche Stadt + passende Kategorie. Nur oeffentliche, aktive Angebote."""
from collections import Counter

from config import db
from models import CartItem, Equipment, EquipmentOwner

COMPLEMENTS = {
    'Kamera': ['Objektiv', 'Power & Kabel', 'Support', 'Stativ', 'Gimbal', 'Audio', 'Ton', 'Licht', 'Grip'],
    'Objektiv': ['Kamera', 'Support', 'Stativ', 'Grip'],
    'Licht': ['Grip', 'Power & Kabel', 'Support', 'Stativ'],
    'Audio': ['Kamera', 'Power & Kabel', 'Support'],
    'Ton': ['Kamera', 'Power & Kabel', 'Support'],
    'Grip': ['Kamera', 'Licht', 'Objektiv'],
    'Support': ['Kamera', 'Licht', 'Objektiv'],
    'Stativ': ['Kamera', 'Licht', 'Objektiv'],
    'Gimbal': ['Kamera', 'Objektiv', 'Power & Kabel'],
    'Power & Kabel': ['Kamera', 'Licht', 'Audio', 'Ton'],
    'Post-Production Hardware': ['Kamera', 'Audio'],
}


def _public_offers():
    away = db.session.query(EquipmentOwner.id).filter(EquipmentOwner.on_vacation.is_(True))
    return Equipment.query.filter(Equipment.is_active.is_(True), Equipment.intent == 'offer',
                                  Equipment.listing_type == 'equipment', Equipment.is_community_owned.is_(False),
                                  db.or_(Equipment.org_visibility.is_(None), Equipment.org_visibility != 'internal'),
                                  ~Equipment.owner_id.in_(away))


def related_for(eq, limit=6):
    from core.request_gate import bring_only
    if not eq or eq.listing_type != 'equipment' or eq.intent == 'request':
        return []
    # 1) zusammen in einem Anfrage-Korb (oder Projekt-Korb) -> echte "oft zusammen geliehen"-Daten
    carts = [c for (c,) in db.session.query(CartItem.cart_id).filter(CartItem.equipment_id == eq.id, CartItem.cart_id.isnot(None)).distinct()]
    together = Counter()
    if carts:
        for (other,) in db.session.query(CartItem.equipment_id).filter(CartItem.cart_id.in_(carts), CartItem.equipment_id != eq.id):
            together[other] += 1
    wanted = COMPLEMENTS.get(eq.type, [])
    candidates = _public_offers().filter(Equipment.id != eq.id, db.or_(
        Equipment.id.in_(list(together) or [-1]), Equipment.owner_id == eq.owner_id,
        db.and_(Equipment.type.in_(wanted or ['-']), Equipment.city == eq.city))).limit(200).all()
    scored = []
    for c in candidates:
        same_owner = c.owner_id == eq.owner_id
        fits = c.type in wanted
        if not (together[c.id] or same_owner or fits):
            continue
        if same_owner and not fits and not together[c.id] and c.type == eq.type:
            continue   # zweite Kamera desselben Anbieters ist keine Ergaenzung
        # "eine Abholung" nur, wenn beide verliehen werden -- beim Mitbringen holt niemand etwas ab (28.11.2026)
        pickup = '' if (bring_only(eq) or bring_only(c)) else ' – eine Abholung'
        reason = ('Oft zusammen angefragt' if together[c.id] else f'Gleiche:r Anbieter:in{pickup}' if same_owner
                  else f'In {c.city}')
        score = together[c.id] * 10 + (5 if same_owner else 0) + (3 if c.city == eq.city else 0) \
            + (len(wanted) - wanted.index(c.type) if fits else 0) * 0.1
        scored.append((score, c, reason))
    scored.sort(key=lambda t: (-t[0], t[1].id))
    return [{'id': c.id, 'name': c.name, 'type': c.type, 'sub_type': c.sub_type, 'city': c.city,
             'equipment_image': c.equipment_image, 'reason': reason} for _, c, reason in scored[:limit]]
