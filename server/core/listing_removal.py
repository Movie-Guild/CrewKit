"""Anzeige entfernen: archivieren oder wirklich loeschen (2026-10-21, GESAMTPRUEFUNG F59). EIN Weg fuer
Anbieter:in (DELETE /equipment/<id>), Moderation (routes/admin.py) und Nachtjob (core/maintenance.py).

Warum: Equipment -> CartItem -> RentalAgreement haengen per "cascade delete" zusammen. Wer eine Anzeige loescht, loescht
damit fremde Ausleihen samt Kommentaren, Schadensfaellen, Zustandsberichten und Aenderungen (Bewertungen blieben als
Waisen). Der Nachtjob tat genau das mit jeder Anzeige, die laenger als 240 Tage deaktiviert war -- ohne Pruefung.
Ausserdem vergibt SQLite die Nummer der zuletzt angelegten, geloeschten Anzeige NEU: nicht mitgeloeschte Sperrtage,
Schadens-Eintraege, Rabatt-Regeln, Ortsberichte, Meldungen und Wanderpokale hingen danach an einer fremden neuen Anzeige.

Regel:
  - Historie vorhanden (Ausleihe/Anfrage, Projekt-Bedarf oder -Bewerbung, Meldung, Schadens-Eintrag, Ortsbericht,
    Community-Vorschlag) -> nur archivieren (unsichtbar, Historie bleibt).
  - sonst wirklich loeschen und ALLES mitnehmen, was an der Nummer haengt.
"""
from datetime import datetime

from config import db


def history_counts(equipment_id):
    """{art: anzahl} der Verweise, die eine Anzeige behalten muss."""
    from models import (CartItem, CommunityEdit, EquipmentDamage, LocationReview, ProjectApplication, ProjectEquipment,
                        Report)
    counts = {
        'ausleihen': CartItem.query.filter_by(equipment_id=equipment_id).count(),
        'projekte': ProjectEquipment.query.filter_by(equipment_id=equipment_id).count()
                    + ProjectApplication.query.filter_by(offered_equipment_id=equipment_id).count(),
        'meldungen': Report.query.filter_by(reported_equipment_id=equipment_id).count(),
        'schaeden': EquipmentDamage.query.filter_by(equipment_id=equipment_id).count(),
        'ortsberichte': LocationReview.query.filter_by(equipment_id=equipment_id).count(),
        'vorschlaege': CommunityEdit.query.filter_by(equipment_id=equipment_id).count(),
    }
    return {k: v for k, v in counts.items() if v}


def remove_listing(equipment, *, now=None):
    """-> 'archived' | 'deleted'. Commit macht der Aufrufer."""
    from models import (DiscountRule, EquipmentBlockedDate, EquipmentServiceEntry, Thread, TravelingBadge)
    now = now or datetime.utcnow()
    if history_counts(equipment.id):
        if equipment.is_active:
            equipment.is_active = False
            equipment.deactivated_at = equipment.deactivated_at or now
        return 'archived'
    eid = equipment.id
    # Was nicht per cascade mitgeht (siehe Modul-Kommentar)
    EquipmentBlockedDate.query.filter_by(equipment_id=eid).delete(synchronize_session=False)
    EquipmentServiceEntry.query.filter_by(equipment_id=eid).delete(synchronize_session=False)
    DiscountRule.query.filter_by(equipment_id=eid).delete(synchronize_session=False)
    Thread.query.filter_by(equipment_id=eid).update({'equipment_id': None}, synchronize_session=False)
    TravelingBadge.query.filter_by(holder_type='equipment', holder_id=eid, ended_at=None).update(
        {'ended_at': now}, synchronize_session=False)
    db.session.delete(equipment)
    return 'deleted'


def backfill_listed_at(log=print, now=None):
    """Einmalig (2026-10-21, F60): Anzeigen ohne Einstell-Datum bekommen "jetzt". Neue Anzeigen bekamen nie listed_at --
    sie liefen nie ab (120 Tage), es gab keine Verlaengerungs-Erinnerung, und in "neueste zuerst" standen sie hinten.
    Die Frist beginnt damit ab heute, keine Anzeige laeuft sofort ab. MaintenanceRun: nur ein Server-Prozess."""
    from sqlalchemy.exc import IntegrityError
    from models import Equipment, MaintenanceRun
    try:
        db.session.add(MaintenanceRun(name='listed_at_backfill_2026_10_21'))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return 0
    now = now or datetime.utcnow()
    n = Equipment.query.filter(Equipment.listed_at.is_(None)).update({'listed_at': now}, synchronize_session=False)
    db.session.commit()
    if n:
        log(f'{n} Anzeigen ohne Einstell-Datum: listed_at gesetzt (Ablauf-Frist beginnt jetzt)')
    return n
