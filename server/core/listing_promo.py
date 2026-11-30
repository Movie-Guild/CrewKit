"""Hervorheben (2026-10-22, Gruender-Entscheidung, GESAMTPRUEFUNG § 6 Frage 3):

1. Anheften: EINE Anzeige je Anbieter-Konto steht ganz oben im eigenen Profil (wie "Creator's Pick"). Equipment.pinned_at.
2. Hochschieben: Anzeige in Entdecken wieder nach oben (wie Kleinanzeigen) -- kostenlos, hoechstens alle BUMP_DAYS Tage je
   Anzeige. Die Liste sortiert nach max(eingestellt, hochgeschoben); Verlaengern (Ablauf-Frist) schiebt NICHT mehr nach oben,
   sonst liesse sich die Reihenfolge per Dauer-Klick auf "Verlaengern" kapern.
3. Tipp der Woche: Admins waehlen Anzeigen aus (FeaturedEquipment mit admin_id), oben in Entdecken, MAX_TIPS gleichzeitig.
"""
from datetime import datetime, timedelta

from config import db

BUMP_DAYS = 7
TIP_DAYS = 7
MAX_TIPS = 6


def next_bump_at(equipment):
    """Ab wann wieder hochschieben geht (None = jetzt)."""
    last = max([d for d in (equipment.bumped_at, equipment.listed_at) if d], default=None)
    if last is None:
        return None
    nxt = last + timedelta(days=BUMP_DAYS)
    return nxt if nxt > datetime.utcnow() else None


def pin(equipment, on=True):
    """Anheften (loest die bisherige Anheftung desselben Anbieter-Kontos) oder loesen."""
    from models import Equipment
    if on:
        Equipment.query.filter(Equipment.owner_id == equipment.owner_id, Equipment.id != equipment.id,
                               Equipment.pinned_at.isnot(None)).update({'pinned_at': None}, synchronize_session=False)
        equipment.pinned_at = datetime.utcnow()
    else:
        equipment.pinned_at = None


def current_tips(now=None):
    """Aktuelle Tipps der Woche (nur aktive, oeffentliche Anzeigen), neueste zuerst."""
    from models import Equipment, FeaturedEquipment
    now = now or datetime.utcnow()
    rows = (FeaturedEquipment.query.join(Equipment, Equipment.id == FeaturedEquipment.equipment_id)
            .filter(FeaturedEquipment.admin_id.isnot(None), FeaturedEquipment.ends_at > now,
                    db.or_(FeaturedEquipment.starts_at.is_(None), FeaturedEquipment.starts_at <= now),
                    Equipment.is_active.is_(True),
                    db.or_(Equipment.org_visibility.is_(None), Equipment.org_visibility != 'internal'))
            .order_by(FeaturedEquipment.starts_at.desc()).limit(MAX_TIPS).all())
    return rows


def migrate_old_features(log=print):
    """Einmalig: alte Selbst-"Featured"-Zeilen (EquipMe, ohne admin_id) -> Anheftung im Profil (je Konto die neueste)."""
    from sqlalchemy.exc import IntegrityError
    from models import Equipment, FeaturedEquipment, MaintenanceRun
    try:
        db.session.add(MaintenanceRun(name='featured_to_pins_2026_10_22'))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return 0
    old = FeaturedEquipment.query.filter(FeaturedEquipment.admin_id.is_(None)).order_by(FeaturedEquipment.id).all()
    pinned = {}
    for row in old:
        eq = Equipment.query.get(row.equipment_id) if row.equipment_id else None
        if eq is not None and eq.owner_id is not None:
            pinned[eq.owner_id] = eq   # spaetere Zeile gewinnt
        db.session.delete(row)
    now = datetime.utcnow()
    for eq in pinned.values():
        if not Equipment.query.filter(Equipment.owner_id == eq.owner_id, Equipment.pinned_at.isnot(None)).count():
            eq.pinned_at = now
    db.session.commit()
    if old:
        log(f'Hervorheben: {len(old)} alte Featured-Eintraege -> {len(pinned)} Anheftung(en) im Profil')
    return len(old)
