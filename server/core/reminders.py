"""Erinnerung am Vortag von Abholung und Rueckgabe (Glocke + Mail nach Profil-Einstellung). Vorbild Carsharing/Booking: weniger verpasste Uebergaben."""
from datetime import datetime, timedelta

from config import db
from core.rental_flow import label, local_day, notify_party, owner_name, renter_name, today_local
from models import RentalAgreement

# Beta: nach der verbindlichen Bestaetigung sofort 'active' (core/rental_flow.py); 'both-accepted' nur als Rueckfall
OPEN_STATUSES = ('both-accepted', 'active')
TIP = 'Sprecht Uhrzeit und Treffpunkt im Chat ab. Macht bei der Übergabe Zustandsfotos in CrewKit.'


def _send(agreement, title, owner_text, renter_text):
    notify_party(agreement, 'owner', title, owner_text)
    notify_party(agreement, 'user', title, renter_text)


def send_return_reminders(today=None, log=print):
    """Rueckgabetag und Tag danach (Paket 3, B7, 2026-11-07): laufende Ausleihen ohne vollstaendige Rueckgabe, je einmal. Am letzten Ausleihtag
    „Heute: Rückgabe“ an beide, ab dem Tag danach (bis 14 Tage) „Rückgabe überfällig“ an beide. Aelter: nichts mehr (haengen gebliebene
    Alt-Ausleihen sollen nicht ploetzlich Mails ausloesen). Laeuft mit send_handover_reminders im selben Nachtjob."""
    from core.return_overdue import REMINDER_WINDOW_DAYS
    today = today or today_local()
    now = datetime.utcnow()
    sent = 0
    rows = RentalAgreement.query.filter(
        RentalAgreement.agreement_status == 'active',
        db.or_(RentalAgreement.return_day_reminded_at.is_(None), RentalAgreement.overdue_reminded_at.is_(None))).all()
    for ag in rows:
        if ag.user_return_confirmed and ag.owner_return_confirmed:
            continue
        end = local_day(ag.rental_end_date) or local_day(ag.rental_start_date)
        if end is None:
            continue
        late = (today - end).days
        what, owner, renter = label(ag), owner_name(ag), renter_name(ag)
        if late == 0 and ag.return_day_reminded_at is None:
            _send(ag, 'Heute: Rückgabe',
                  f'Heute ist der letzte Tag der Ausleihe von {what}: {renter} gibt es heute zurück. Bestätigt die Rückgabe danach in CrewKit.',
                  f'Heute ist der letzte Tag der Ausleihe von {what}: Gib es heute an {owner} zurück und bestätigt die Rückgabe in CrewKit.')
            ag.return_day_reminded_at = now
            sent += 1
        elif 1 <= late <= REMINDER_WINDOW_DAYS and ag.overdue_reminded_at is None:
            _send(ag, 'Rückgabe überfällig?',
                  f'Die Ausleihe von {what} ist seit {late} {"Tag" if late == 1 else "Tagen"} zu Ende, die Rückgabe ist noch nicht bestätigt. '
                  f'Sprich mit {renter}. Klappt es nicht, kannst du die Rückgabe in der Ausleihe als überfällig melden.',
                  f'Die Ausleihe von {what} ist seit {late} {"Tag" if late == 1 else "Tagen"} zu Ende, die Rückgabe ist noch nicht bestätigt. '
                  f'Gib es an {owner} zurück und bestätigt die Rückgabe in CrewKit. Habt ihr etwas anderes abgesprochen, schreib es im Chat.')
            ag.overdue_reminded_at = now
            sent += 1
    db.session.commit()
    if sent:
        log(f'{sent} Rückgabe-Erinnerungen gesendet')
    return sent


def send_handover_reminders(today=None, log=print):
    """Fuer alle Ausleihen mit Abholung oder Rueckgabe MORGEN (Berliner Datum) je einmal erinnern.
    Laeuft zweimal am Tag (core/maintenance.py): wer erst nach dem ersten Lauf bestaetigt, bekommt die zweite."""
    tomorrow = (today or today_local()) + timedelta(days=1)
    now = datetime.utcnow()
    sent = 0
    open_ones = RentalAgreement.query.filter(
        RentalAgreement.agreement_status.in_(OPEN_STATUSES),
        db.or_(RentalAgreement.pickup_reminded_at.is_(None), RentalAgreement.return_reminded_at.is_(None)),
    ).all()
    for ag in open_ones:
        start, end = local_day(ag.rental_start_date), local_day(ag.rental_end_date) or local_day(ag.rental_start_date)
        what, owner, renter = label(ag), owner_name(ag), renter_name(ag)
        if ag.pickup_reminded_at is None and start == tomorrow and not ag.handed_over_at:
            if end == start:   # Ein-Tages-Ausleihe: eine Erinnerung fuer beides
                _send(ag, 'Morgen: Übergabe und Rückgabe',
                      f'Morgen gibst du {what} an {renter} und bekommst es am selben Tag zurück. {TIP}',
                      f'Morgen holst du {what} bei {owner} ab und gibst es am selben Tag zurück. {TIP}')
                ag.return_reminded_at = now
            else:
                _send(ag, 'Morgen: Übergabe',
                      f'Morgen gibst du {what} an {renter}. {TIP}',
                      f'Morgen holst du {what} bei {owner} ab. {TIP}')
            ag.pickup_reminded_at = now
            sent += 1
        elif ag.return_reminded_at is None and end == tomorrow and not (ag.user_return_confirmed and ag.owner_return_confirmed):
            _send(ag, 'Morgen: Rückgabe',
                  f'Morgen bekommst du {what} von {renter} zurück. Prüft den Zustand gemeinsam und bestätigt die Rückgabe in CrewKit.',
                  f'Morgen gibst du {what} an {owner} zurück. Prüft den Zustand gemeinsam und bestätigt die Rückgabe in CrewKit.')
            ag.return_reminded_at = now
            sent += 1
    db.session.commit()
    if sent:
        log(f'{sent} Übergabe-Erinnerungen gesendet')
    return sent
