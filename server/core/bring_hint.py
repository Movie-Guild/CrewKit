"""Einmaliger Hinweis „Selbst mitbringen“ an bestehende Anbieter:innen (2026-11-07, Paket 1 „Sichtbar“).

Alle bisherigen Anzeigen stehen auf „frei verleihbar“, weil die Wahl „Ich bringe es selbst mit“ tief im Formular steckte.
Jede Person mit mindestens einer aktiven Equipment-Anzeige zum Verleihen und OHNE eine „mitbringen“-Anzeige bekommt EINMAL
eine Glocke (keine Mail). Der Nachtjob (core/maintenance.py) ruft das auf; der eindeutige Name in MaintenanceRun sorgt dafuer,
dass es genau einmal passiert (auch bei mehreren Server-Prozessen).
"""
from sqlalchemy.exc import IntegrityError

from config import db
from core.notifications import create_notification
from models import Equipment, EquipmentOwner, MaintenanceRun

RUN_NAME = 'bring_option_hint_2026_11_07'
TITLE = '💡 Nicht alles muss verliehen werden'
BODY = ('Du kannst Equipment auch einstellen und selbst mitbringen: Projekte laden dich dann samt Gerät ein, '
        'du gibst nichts aus der Hand. Stell dafür eine Anzeige auf „Ich bringe es selbst mit“ um.')


def _lend_owner_ids():
    """Anbieter-Konten mit aktivem Equipment zum Verleihen, ohne aktive „mitbringen“-Anzeige."""
    base = [Equipment.is_active.is_(True), Equipment.listing_type == 'equipment', Equipment.intent != 'request',
            Equipment.owner_id.isnot(None)]
    lend = {row[0] for row in db.session.query(Equipment.owner_id).filter(*base, Equipment.availability_type != 'with_owner').distinct()}
    bring = {row[0] for row in db.session.query(Equipment.owner_id).filter(*base, Equipment.availability_type == 'with_owner').distinct()}
    return sorted(lend - bring)


def announce_bring_option(log=print):
    """Einmalig: Glocke an die Anbieter:innen. Gibt die Zahl der Glocken zurueck (0 = lief schon)."""
    from core.sessions import is_reachable
    from core.system_accounts import system_kind
    try:
        db.session.add(MaintenanceRun(name=RUN_NAME))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return 0
    sent = 0
    for owner_id in _lend_owner_ids():
        owner = db.session.get(EquipmentOwner, owner_id)
        if owner is None or system_kind(owner) or not is_reachable(owner):
            continue
        create_notification(owner_id, 'owner', TITLE, BODY, notif_type='info', action_url='/list_equipment', action_label='Anzeige aufgeben')
        sent += 1
    db.session.commit()
    log(f'Hinweis „Selbst mitbringen“: {sent} Glocke(n)')
    return sent
