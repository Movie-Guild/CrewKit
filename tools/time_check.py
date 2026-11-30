#!/usr/bin/env python3
"""Zeit-Randfaelle (4.11.2026): Kalendertag in deutscher Zeit, Sommerzeit-Wechsel, Schaltjahr, Stunden-Fristen der Absage, Grenzen auf die Sekunde.
Reine Funktionen, ohne Datenbank (core/rental_flow.local_day, core/rental_policy). Laeuft unter Python 3.9 und 3.11 (live: 3.11) -- beide muessen dasselbe ergeben.
Aufruf (im Ordner EquipMe/server/):  ./venv311/bin/python ../tools/time_check.py
"""
import os
import sys
from datetime import date, datetime, timedelta

sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production':
    sys.exit('Nur lokal ausfuehren.')

from app import app  # noqa: E402,F401  (importiert die Module in der richtigen Reihenfolge)
from core import rental_policy as policy  # noqa: E402
from core.rental_flow import BERLIN, local_day  # noqa: E402
from models import RentalAgreement  # noqa: E402

results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


with app.app_context():
    print('\n== Kalendertag in deutscher Zeit (local_day) ==')
    CASES = [
        ('2026-10-12', date(2026, 10, 12), 'nur Datum'),
        ('2026-10-11T22:00:00.000Z', date(2026, 10, 12), 'Browser-Zeit: 22:00 Weltzeit = 0:00 Sommerzeit des naechsten Tages'),
        ('2026-10-11T21:59:59.999Z', date(2026, 10, 11), 'eine Millisekunde davor: noch der 11.'),
        ('2026-01-14T23:00:00.000Z', date(2026, 1, 15), 'Winterzeit: 23:00 Weltzeit = 0:00 des naechsten Tages'),
        ('2026-01-14T22:59:59.000Z', date(2026, 1, 14), 'Winterzeit, eine Sekunde davor'),
        ('2026-03-28T23:00:00.000Z', date(2026, 3, 29), 'Sommerzeit beginnt am 29.3.: 0:00 Winterzeit'),
        ('2026-03-29T22:00:00.000Z', date(2026, 3, 30), 'Tag nach dem Wechsel: 0:00 Sommerzeit = 22:00 Weltzeit'),
        ('2026-03-29T21:59:59.000Z', date(2026, 3, 29), 'noch der 29.3. (Sommerzeit)'),
        ('2026-10-24T22:00:00.000Z', date(2026, 10, 25), 'Sommerzeit endet am 25.10.: 0:00 Sommerzeit'),
        ('2026-10-25T22:59:59.000Z', date(2026, 10, 25), 'der 25.10. dauert 25 Stunden: 23:59:59 Winterzeit = 22:59:59 Weltzeit'),
        ('2026-10-25T23:00:00.000Z', date(2026, 10, 26), 'danach der 26.10.'),
        ('2026-10-12T00:00:00+02:00', date(2026, 10, 12), 'mit Versatz +02:00'),
        ('2026-10-12T00:00:00', date(2026, 10, 12), 'ohne Zeitzone: so lassen'),
        ('2026-10-12 08:00', date(2026, 10, 12), 'Leerzeichen statt T'),
        ('2028-02-29', date(2028, 2, 29), 'Schaltjahr: 29.2.2028 gibt es'),
        ('2027-02-29', None, '29.2.2027 gibt es nicht'),
        ('2026-13-01', None, 'Monat 13'),
        ('2026-02-30T00:00:00Z', None, '30.2. mit Uhrzeit'),
        ('', None, 'leer'),
        (None, None, 'None'),
        ('morgen', None, 'Text'),
        ('2026-12-31T23:30:00.000Z', date(2027, 1, 1), 'Jahreswechsel: 0:30 Winterzeit am 1.1.'),
        ('0001-01-01T00:00:00Z', date(1, 1, 1), 'ganz kleines Datum (Berlin ist 53 Minuten voraus: gleicher Tag)'),
        ('9999-12-31T23:59:59Z', None, 'ganz grosses Datum: Berlin liegt schon im Jahr 10000 -> None statt Ausnahme'),
    ]
    for text, want, label in CASES:
        try:
            got = local_day(text)
        except Exception as exc:  # noqa: BLE001
            got = f'Ausnahme {type(exc).__name__}: {exc}'
        check(f'{label}: {text!r} -> {want}', got == want, got)
    check('Ein date bleibt ein date, ein datetime mit Zeitzone wird umgerechnet', local_day(date(2026, 5, 5)) == date(2026, 5, 5)
          and local_day(datetime(2026, 10, 11, 22, 0, tzinfo=__import__('datetime').timezone.utc)) == date(2026, 10, 12))

    print('\n== Anzahl Tage (rental_days) ==')


    def ag(start, end, **kw):
        return RentalAgreement(rental_start_date=start, rental_end_date=end, **kw)


    check('Mo-Di = 2 Tage, ein Tag = 1, Ende vor Start = 1 (nie 0 oder negativ)',
          policy.rental_days(ag('2026-10-12', '2026-10-13')) == 2 and policy.rental_days(ag('2026-10-12', '2026-10-12')) == 1
          and policy.rental_days(ag('2026-10-13', '2026-10-12')) == 1)
    check('Ueber den Sommerzeit-Wechsel gezaehlt wie sonst (28.-30.3. = 3 Tage, 24.-26.10. = 3 Tage)',
          policy.rental_days(ag('2026-03-28', '2026-03-30')) == 3 and policy.rental_days(ag('2026-10-24', '2026-10-26')) == 3)
    check('Browser-Zeiten (Weltzeit) ueber die Sommerzeit-Grenze: 28.3.23:00Z bis 30.3.21:59Z = 2 Tage (29. + 30.3.)',
          policy.rental_days(ag('2026-03-28T23:00:00.000Z', '2026-03-30T21:59:00.000Z')) == 2)
    check('Kaputte Daten: 1 Tag statt Absturz', policy.rental_days(ag('x', None)) == 1)
    check('Schaltjahr: 28.2.-1.3.2028 = 3 Tage, 2027 = 2 Tage', policy.rental_days(ag('2028-02-28', '2028-03-01')) == 3 and policy.rental_days(ag('2027-02-28', '2027-03-01')) == 2)

    print('\n== Beginn und Frist der Absage ==')
    start = policy.start_moment_utc(ag('2026-10-12', '2026-10-12'))
    check('Beginn = 0:00 deutsche Zeit des ersten Tages als Weltzeit (Sommerzeit: 11.10. 22:00)', start == datetime(2026, 10, 11, 22, 0), start)
    check('Winterzeit: 15.1. 0:00 = 14.1. 23:00 Weltzeit', policy.start_moment_utc(ag('2026-01-15', '2026-01-15')) == datetime(2026, 1, 14, 23, 0))
    check('Am Tag der Zeitumstellung: 29.3. 0:00 Winterzeit = 28.3. 23:00 Weltzeit', policy.start_moment_utc(ag('2026-03-29', '2026-03-29')) == datetime(2026, 3, 28, 23, 0))
    check('Kaputter Beginn: None statt Absturz', policy.start_moment_utc(ag('x', 'y')) is None and policy.deadline_utc(ag('x', 'y'), 'klein') is None)
    check('Fristen in STUNDEN vor Beginn: klein 24, mittel 72, gross 168', all(policy.deadline_utc(ag('2026-10-12', '2026-10-12'), t) == start - timedelta(hours=h)
          for t, h in (('klein', 24), ('mittel', 72), ('gross', 168))))

    a = ag('2026-10-12', '2026-10-13', agreement_status='active', confirmed_at=datetime(2026, 10, 1, 12, 0))
    a.cancel_deadline_at, a.cancel_tier = start - timedelta(hours=24), 'klein'
    deadline = a.cancel_deadline_at
    check('Eine Sekunde vor der Frist: kostenlos', policy.classify_cancel(a, now=deadline - timedelta(seconds=1)) == 'free')
    check('Genau auf die Sekunde der Frist: schon "spaet" (Frist gilt bis AUSSCHLIESSLICH)', policy.classify_cancel(a, now=deadline) == 'late')
    check('Eine Sekunde nach der Frist: spaet', policy.classify_cancel(a, now=deadline + timedelta(seconds=1)) == 'late')
    check('Eine Sekunde vor Beginn: spaet', policy.classify_cancel(a, now=start - timedelta(seconds=1)) == 'late')
    check('Genau zum Beginn: nach Beginn', policy.classify_cancel(a, now=start) == 'after_start')
    check('Lange nach Beginn: nach Beginn', policy.classify_cancel(a, now=start + timedelta(days=30)) == 'after_start')
    b = ag('2026-10-12', '2026-10-13', agreement_status='active', confirmed_at=deadline + timedelta(hours=5))
    b.cancel_deadline_at, b.cancel_tier = deadline, 'klein'
    check('Bedenkzeit 30 Minuten nach der Bestaetigung: auch nach der Frist kostenlos (bis auf die Sekunde)',
          policy.classify_cancel(b, now=b.confirmed_at + timedelta(minutes=30)) == 'free' and policy.classify_cancel(b, now=b.confirmed_at + timedelta(minutes=30, seconds=1)) == 'late')
    c = ag('2026-10-12', '2026-10-13', agreement_status='active')
    check('Ohne Bestaetigungszeit und ohne Frist (Altdaten): berechnet neu, kein Absturz', policy.classify_cancel(c, now=start - timedelta(days=10)) in ('free', 'late', 'after_start'))
    d = ag(None, None, agreement_status='active')
    check('Ohne Datum (kaputte Zeile): "free" statt Absturz', policy.classify_cancel(d) == 'free')


print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
