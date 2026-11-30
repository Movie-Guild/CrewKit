"""Ueberfaellige Rueckgabe (2026-11-07, Paket 3, B7).

Heute gab es nur die Erinnerung am Vortag (core/reminders.py). Jetzt: Erinnerung am Rueckgabetag und am Tag danach (Nachtjob), und die
Verleih-Seite kann die Rueckgabe als ueberfaellig MELDEN: Die Mieter:in bekommt eine Glocke (+ Mail), die Admins einen Fall (Meldung mit
Kategorie `overdue_return`), und die Rueckgabe zaehlt in der „Pünktlichkeit“ der Mieter:in (`return_on_time = False`, mit Stellungnahme und
Widerspruch wie jeder negative Eintrag, core/reliability.py). Die Verleih-Seite kann `on_time` beim Bestaetigen der Rueckgabe weiter selbst setzen.
"""
import json
from datetime import datetime

from core.rental_flow import label, local_day, notify_party, owner_name, renter_name, today_local

OVERDUE_FROM_DAYS = 1       # ab dem Tag NACH dem letzten Ausleihtag
REMINDER_WINDOW_DAYS = 14   # aelter: keine automatische Erinnerung mehr (wie der Meldezeitraum, core/report_snapshot.py)
CATEGORY = 'overdue_return'


def days_late(agreement, today=None):
    """Tage seit dem letzten Ausleihtag (Berliner Datum); 0 und weniger = nicht ueberfaellig. Nur laufende Ausleihen ohne vollstaendige Rueckgabe."""
    if agreement.agreement_status != 'active' or (agreement.user_return_confirmed and agreement.owner_return_confirmed):
        return 0
    end = local_day(agreement.rental_end_date) or local_day(agreement.rental_start_date)
    if not end:
        return 0
    return ((today or today_local()) - end).days


def is_overdue(agreement, today=None):
    return days_late(agreement, today) >= OVERDUE_FROM_DAYS


def report_overdue(agreement, owner_keys, today=None):
    """Verleih-Seite meldet die Rueckgabe als ueberfaellig. -> (ok, fehlertext). Kein commit."""
    from config import db
    from core import report_snapshot as rs
    from core.cases import announce
    from models import Report
    if not agreement.handed_over_at:
        return False, 'Es ist nicht vermerkt, dass das Gerät übergeben wurde. Bestätige zuerst die Übergabe.'
    if agreement.overdue_reported_at:
        return False, 'Du hast die Rückgabe schon als überfällig gemeldet.'
    late = days_late(agreement, today)
    if late < OVERDUE_FROM_DAYS:
        return False, 'Die Rückgabe ist noch nicht überfällig. Das geht ab dem Tag nach dem letzten Ausleihtag.'
    snapshot, error = rs.rental_snapshot(agreement.id, owner_keys)
    if error and 'Meldezeitraum' not in error:
        return False, error
    if not snapshot:   # nach 14 Tagen: schlanker Stand statt Absage (die Meldung ist hier der Beleg)
        snapshot = {'rental': {'id': agreement.id, 'label': label(agreement), 'status': agreement.agreement_status}}
    agreement.overdue_reported_at = datetime.utcnow()
    agreement.return_on_time = False
    description = f'Rückgabe seit {late} {"Tag" if late == 1 else "Tagen"} überfällig (letzter Ausleihtag: {local_day(agreement.rental_end_date)}).'
    report = Report(reporter_id=agreement.owner_id, reporter_type='owner', report_type='rental', reported_user_id=agreement.user_id,
                    reported_agreement_id=agreement.id, category=CATEGORY, description=description,
                    snapshot=json.dumps(snapshot, ensure_ascii=False), status='pending', created_at=datetime.utcnow())
    db.session.add(report)
    db.session.flush()
    announce('report', report.id, '⚠️ Rückgabe überfällig gemeldet', f'{label(agreement)}: {description}')
    notify_party(agreement, 'user', '⏰ Rückgabe überfällig',
                 f'{owner_name(agreement)} hat gemeldet: Die Rückgabe von {label(agreement)} ist überfällig. '
                 'Bitte gib das Gerät zurück und bestätigt die Rückgabe in CrewKit. Habt ihr etwas anderes abgesprochen, schreib es im Chat.')
    return True, None
