#!/usr/bin/env python3
"""Erinnerung am Vortag von Abholung/Rueckgabe (core/reminders.py). NUR LOKAL; sichert die Datenbank und stellt sie
am Ende wieder her.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/reminder_check.py
"""
import os
import sqlite3
import sys
import tempfile
sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db'):
    sys.exit('Nur lokal im Ordner EquipMe/server/ ausfuehren.')
_backup_path = os.path.join(tempfile.mkdtemp(), 'app_backup.db')
with sqlite3.connect('instance/app.db') as _src, sqlite3.connect(_backup_path) as _bak:
    _src.backup(_bak)
from datetime import date, datetime, timedelta
from app import app, db
import core.rental_flow as _flow
from core.reminders import send_handover_reminders
from models import RentalAgreement, SystemNotification

MAILS = []
_flow.send_email = lambda to, subject, body: MAILS.append((to, subject)) or True
results = []
def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))

TODAY = date(2026, 11, 2)
def iso(d):
    return d.isoformat()

def bells(ag, title):
    return SystemNotification.query.filter(SystemNotification.title == title, SystemNotification.action_url == f'/handle/agreements/{ag.id}').count()

def run(today=TODAY):
    return send_handover_reminders(today=today, log=lambda *_: None)

try:
    with app.app_context():
        ags = RentalAgreement.query.filter(RentalAgreement.owner_id.isnot(None), RentalAgreement.user_id.isnot(None)).limit(4).all()
        assert len(ags) >= 4, 'zu wenige Ausleihen in der lokalen DB'
        # Alle anderen Ausleihen aus dem Spiel nehmen, damit nur die Testfaelle zaehlen
        RentalAgreement.query.filter(~RentalAgreement.id.in_([a.id for a in ags])).update(
            {RentalAgreement.pickup_reminded_at: datetime.utcnow(), RentalAgreement.return_reminded_at: datetime.utcnow()},
            synchronize_session=False)
        multi, single, pending, handed = ags
        for ag in ags:
            ag.agreement_status, ag.handed_over_at = 'active', None
            ag.pickup_reminded_at = ag.return_reminded_at = None
            ag.user_return_confirmed = ag.owner_return_confirmed = False
        tomorrow = TODAY + timedelta(days=1)
        multi.rental_start_date, multi.rental_end_date = iso(tomorrow), iso(tomorrow + timedelta(days=2))
        single.rental_start_date = single.rental_end_date = iso(tomorrow) + 'T00:00:00.000Z'   # Weltzeit-Format der Oberflaeche
        pending.agreement_status = 'in-progress'
        pending.rental_start_date, pending.rental_end_date = iso(tomorrow), iso(tomorrow)
        handed.rental_start_date, handed.rental_end_date = iso(tomorrow), iso(tomorrow + timedelta(days=5))
        handed.handed_over_at = datetime.utcnow()
        db.session.commit()

        print('\n== Vortag der Abholung ==')
        MAILS.clear()
        n = run()
        check('Zwei Erinnerungen (mehrtaegig + eintaegig)', n == 2, n)
        check('Mehrtaegig: beide Seiten bekommen "Morgen: Übergabe"', bells(multi, 'Morgen: Übergabe') == 2, bells(multi, 'Morgen: Übergabe'))
        check('Eintaegig: eine gemeinsame Erinnerung fuer beide Seiten', bells(single, 'Morgen: Übergabe und Rückgabe') == 2)
        check('Eintaegig: Rueckgabe gilt als erinnert', single.return_reminded_at is not None)
        check('Noch nicht bestaetigt (in-progress): keine Erinnerung', bells(pending, 'Morgen: Übergabe') == 0 and pending.pickup_reminded_at is None)
        check('Schon uebergeben: keine Abhol-Erinnerung', bells(handed, 'Morgen: Übergabe') == 0)
        check('Mails nur an Personen mit Mail-Wunsch, Betreff mit CrewKit', all(s.startswith('CrewKit') for _, s in MAILS), MAILS[:2])
        check('Zweiter Lauf am selben Tag: nichts doppelt', run() == 0 and bells(multi, 'Morgen: Übergabe') == 2)

        print('\n== Vortag der Rueckgabe ==')
        n = run(TODAY + timedelta(days=2))
        check('Mehrtaegig: Rueckgabe-Erinnerung an beide Seiten', n == 1 and bells(multi, 'Morgen: Rückgabe') == 2, n)
        check('Eintaegig: keine zweite Rueckgabe-Erinnerung', bells(single, 'Morgen: Rückgabe') == 0)
        check('Nochmal: nichts doppelt', run(TODAY + timedelta(days=2)) == 0)
        handed.owner_return_confirmed = handed.user_return_confirmed = True
        db.session.commit()
        check('Schon zurueckgegeben: keine Rueckgabe-Erinnerung', run(TODAY + timedelta(days=5)) == 0 and bells(handed, 'Morgen: Rückgabe') == 0)
        handed.owner_return_confirmed = handed.user_return_confirmed = False
        handed.agreement_status = 'cancelled'
        db.session.commit()
        check('Abgesagt: keine Erinnerung', run(TODAY + timedelta(days=5)) == 0)
        text = SystemNotification.query.filter_by(title='Morgen: Übergabe').first()
        check('Text nennt Zustandsfotos und Chat', text and 'Zustandsfotos' in text.body and 'Chat' in text.body, text and text.body)
finally:
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
