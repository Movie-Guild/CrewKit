#!/usr/bin/env python3
"""Anfragen ohne Antwort und Zusage nach dem Ende (F237/F238, 21.11.2026): Sperre in routes/rentals.py, core/request_expiry.py
(Erinnerung nach 2 Tagen, Ablauf nach der Frist), Status 'expired' in Anzeige, Admin-Text, Export und Nachtjob.
NUR LOKAL. Sichert die Datenbank vorher und stellt sie danach wieder her (auch nach einem Absturz).

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/expiry_check.py
"""
import atexit
import inspect
import os
import sqlite3
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone

sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db'):
    sys.exit('Nur lokal im Ordner EquipMe/server/ ausfuehren.')
_backup_path = os.path.join(tempfile.mkdtemp(), 'app_backup.db')
with sqlite3.connect('instance/app.db') as _src, sqlite3.connect(_backup_path) as _bak:
    _src.backup(_bak)


def _restore():
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')


atexit.register(_restore)

from app import app, db  # noqa: E402
from config import limiter  # noqa: E402
import core.rental_flow as flow  # noqa: E402
from core import maintenance, request_expiry as rx  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from models import (Equipment, EquipmentOwner, Project, ProjectEquipment, RentalAgreement, RentalChange,  # noqa: E402
                    SystemNotification, User)

limiter.enabled = False
MAILS = []
flow.send_email = lambda to, subject, body: MAILS.append((to, subject)) or True
results = []


def check(label, cond, detail=''):
    results.append(bool(cond))
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def client(role, pid):
    c = app.test_client()
    with app.app_context():
        tok = create_access_token(identity={'id': pid, 'role': role, 'is_super_admin': False},
                                  additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
    c.set_cookie('access_token_cookie', tok)
    return c, h


def call(c, method, url, **kw):
    """Wie live: unbehandelter Fehler = 500 (statt Absturz des Tests)."""
    try:
        return getattr(c, method)(url, **kw)
    except Exception as exc:  # noqa: BLE001
        with app.app_context():
            db.session.rollback()

        class R:
            status_code, json = 500, {'error': type(exc).__name__}

            def get_data(self, as_text=True):
                return ''
        return R()


max_, mh = client('owner', 1)       # Max, Anbieter-Konto 1
anna, ah = client('user', 2)
ANNA = 2
TODAY = date.today()
D = date(2026, 9, 10)                # fester Bezugstag fuer die Fristen (Berliner Tag); in der Vergangenheit, damit utcnow() der Erinnerung danach liegt


def day(n):
    return (TODAY + timedelta(days=n)).isoformat()


def utc(d, hour=10, minute=0):
    return datetime(d.year, d.month, d.day, hour, minute)


COUNTER = [0]


def make_listing(value=100):
    COUNTER[0] += 1
    r = call(max_, 'post', '/equipment', json={
        'name': f'Ablauf-Kamera {COUNTER[0]}', 'type': 'Kamera', 'state': 'Nordrhein-Westfalen', 'city': 'Köln', 'postal_code': '50667',
        'owner_id': 1, 'totalQuantity': 3, 'availableQuantity': 3, 'availability_type': 'freely_rentable'}, headers=mh)
    eid = (r.json or {}).get('equipment', {}).get('id')
    if r.status_code != 201 or not eid:
        sys.exit(f'Anzeige anlegen schlug fehl: {r.status_code} {r.json}')
    call(max_, 'post', '/equipment/price', json={'equipment_id': eid, 'daily_rate': 10}, headers=mh)
    with app.app_context():
        Equipment.query.get(eid).estimated_value = value
        db.session.commit()
    return eid


NEXT = [40]


def new_request(eid, n=None):
    """Anfrage von Anna (echte Tage ab heute); Rueckgabe: Ausleih-Nr."""
    if n is None:
        n = NEXT[0]
        NEXT[0] += 4
    r = call(anna, 'post', '/direct/booking', headers=ah, json={
        'equipment_id': eid, 'user_id': ANNA, 'rental_start_date': day(n), 'rental_end_date': day(n + 1), 'quantity': 1})
    ag = (r.json or {}).get('id')
    if r.status_code != 201 or not ag:
        sys.exit(f'Anfrage schlug fehl: {r.status_code} {r.json}')
    return ag


def setup(ag, created=None, start=None, end=None, **fields):
    with app.app_context():
        a = RentalAgreement.query.get(ag)
        if created is not None:
            a.created_at = created
        if start is not None:
            a.rental_start_date = start.isoformat()
        if end is not None:
            a.rental_end_date = end.isoformat()
        for k, v in fields.items():
            setattr(a, k, v)
        db.session.commit()


def state(ag):
    with app.app_context():
        a = RentalAgreement.query.get(ag)
        return a.agreement_status, a.owner_decision, a.user_decision


def bells(ag, title, rtype=None):
    with app.app_context():
        q = SystemNotification.query.filter(SystemNotification.title == title, SystemNotification.action_url == f'/handle/agreements/{ag}')
        if rtype:
            q = q.filter(SystemNotification.recipient_type == rtype)
        return q.count()


def remind(today):
    with app.app_context():
        return rx.send_request_reminders(today=today, log=lambda *_: None)


def expire(today):
    with app.app_context():
        return rx.expire_stale_requests(today=today, log=lambda *_: None)


EQ = make_listing(100)

# ------------------------------------------------------------------------------------------------------------------
print('\n== F237: Zusage und Bestaetigung nach dem Ende des Zeitraums ==')
a1 = new_request(EQ)
setup(a1, start=TODAY - timedelta(days=6), end=TODAY - timedelta(days=5))
r = call(max_, 'patch', f'/rental/agreements/{a1}', json={'owner_decision': 'accept'}, headers=mh)
check('Zusage nach dem Ende -> 409 mit Hinweis', r.status_code == 409 and 'vorbei' in str(r.json), (r.status_code, r.json))
check('... Anfrage bleibt unveraendert offen', state(a1) == ('in-progress', 'pending', 'created'), state(a1))
r = call(anna, 'patch', f'/rental/agreements/{a1}', json={'user_decision': 'accept'}, headers=ah)
check('Zusage der Mieter:in per PATCH nach dem Ende -> 409', r.status_code == 409 and state(a1)[2] == 'created', (r.status_code, state(a1)))
r = call(max_, 'patch', f'/rental/agreements/{a1}', json={'owner_decision': 'decline'}, headers=mh)
check('Ablehnen nach dem Ende bleibt moeglich', r.status_code < 300 and state(a1)[0] == 'Owner has DECLINED this agreement', (r.status_code, state(a1)))

a2 = new_request(EQ)
setup(a2, start=TODAY - timedelta(days=1), end=TODAY)
r = call(max_, 'patch', f'/rental/agreements/{a2}', json={'owner_decision': 'accept'}, headers=mh)
check('Letzter Tag ist heute: Zusage noch moeglich', r.status_code < 300 and state(a2)[1] == 'accept', (r.status_code, r.json))
r = call(anna, 'post', '/rental/agreements/confirm', json={'ids': [a2], 'terms_accepted': True}, headers=ah)
check('Letzter Tag ist heute: Bestaetigen noch moeglich', r.status_code == 200 and state(a2)[0] == 'active', (r.status_code, r.json, state(a2)))

a3 = new_request(EQ)
r = call(max_, 'patch', f'/rental/agreements/{a3}', json={'owner_decision': 'accept'}, headers=mh)
setup(a3, start=TODAY - timedelta(days=6), end=TODAY - timedelta(days=5))
r = call(anna, 'post', '/rental/agreements/confirm', json={'ids': [a3], 'terms_accepted': True}, headers=ah)
check('Bestaetigen nach dem Ende -> 409 mit Hinweis', r.status_code == 409 and 'vorbei' in str(r.json), (r.status_code, r.json))
check('... Ausleihe bleibt in der Zusage (nicht aktiv)', state(a3) == ('in-progress', 'accept', 'created'), state(a3))

a4 = new_request(EQ)
a5 = new_request(EQ)
for x in (a4, a5):
    call(max_, 'patch', f'/rental/agreements/{x}', json={'owner_decision': 'accept'}, headers=mh)
setup(a5, start=TODAY - timedelta(days=6), end=TODAY - timedelta(days=5))
r = call(anna, 'post', '/rental/agreements/confirm', json={'ids': [a4, a5], 'terms_accepted': True}, headers=ah)
check('Sammel-Bestaetigung mit einer abgelaufenen -> 409, alles oder nichts', r.status_code == 409 and state(a4) == ('in-progress', 'accept', 'created'),
      (r.status_code, r.json, state(a4)))

# ------------------------------------------------------------------------------------------------------------------
print('\n== F238: Frist (Berliner Tage) ==')


def dl(created, start, which='owner', decided=None):
    a = RentalAgreement(created_at=created, rental_start_date=start.isoformat() if hasattr(start, 'isoformat') else start,
                        owner_decided_at=decided, agreement_status='in-progress')
    with app.app_context():
        return rx.deadline_day(a, which)


for label_, start, want in (
        ('Beginn morgen -> Frist morgen (Antwort bis zum Beginn-Tag minus 1, mindestens bis zum Tag nach der Anfrage)', D + timedelta(days=1), D + timedelta(days=1)),
        ('Beginn heute -> Frist morgen', D, D + timedelta(days=1)),
        ('Beginn in 4 Tagen -> Frist 1 Tag vor Beginn', D + timedelta(days=4), D + timedelta(days=3)),
        ('Beginn in 20 Tagen -> hoechstens 7 Tage', D + timedelta(days=20), D + timedelta(days=7)),
        ('Beginn in 8 Tagen -> 7 Tage', D + timedelta(days=8), D + timedelta(days=7)),
        ('Beginn in 9 Tagen -> 7 Tage', D + timedelta(days=9), D + timedelta(days=7)),
        ('Beginn schon vorbei -> Frist morgen', D - timedelta(days=3), D + timedelta(days=1)),
        ('Beginn kein Datum -> 7 Tage', None, D + timedelta(days=7)),
        ('Beginn kein gueltiges Datum -> 7 Tage', 'abc', D + timedelta(days=7))):
    check(f'Frist: {label_}', dl(utc(D), start) == want, dl(utc(D), start))
check('Frist: Anfrage kurz nach Mitternacht Berliner Zeit (UTC noch am Vortag) zaehlt fuer den Berliner Tag',
      dl(utc(D - timedelta(days=1), 23, 30), D + timedelta(days=20)) == D + timedelta(days=7), dl(utc(D - timedelta(days=1), 23, 30), D + timedelta(days=20)))
check('Frist Mieter:in-Stufe: Uhr startet mit der Zusage, nicht mit der Anfrage',
      dl(utc(D - timedelta(days=5)), D + timedelta(days=30), 'renter', decided=utc(D + timedelta(days=1))) == D + timedelta(days=8),
      dl(utc(D - timedelta(days=5)), D + timedelta(days=30), 'renter', decided=utc(D + timedelta(days=1))))
with app.app_context():
    probe = RentalAgreement(agreement_status='in-progress', owner_decision='pending', user_decision='created')
    check('Stufe: offene Anfrage = owner', rx.stage(probe) == 'owner')
    probe.owner_decision = 'accept'
    check('Stufe: zugesagt, nicht bestaetigt = renter', rx.stage(probe) == 'renter')
    probe.user_decision = 'accept'
    check('Stufe: beide zugesagt = keine', rx.stage(probe) is None)
    probe.user_decision, probe.owner_decision, probe.agreement_status = 'created', 'pending', 'active'
    check('Stufe: laufende Ausleihe = keine', rx.stage(probe) is None)

# ------------------------------------------------------------------------------------------------------------------
print('\n== F238: Erinnerung an die Verleih-Seite ==')
T = 'Anfrage wartet auf deine Antwort'
s1 = new_request(EQ)
setup(s1, created=utc(D), start=D + timedelta(days=20), end=D + timedelta(days=21))
remind(D)
check('Am Tag der Anfrage keine Erinnerung', bells(s1, T) == 0, bells(s1, T))
remind(D + timedelta(days=1))
check('Nach 1 Tag (Frist weit weg) keine Erinnerung', bells(s1, T) == 0, bells(s1, T))
MAILS.clear()
with app.app_context():
    owner = EquipmentOwner.query.get(1)
    linked = User.query.filter_by(email_hash=owner.email_hash).first() if owner.email_hash else None
    (linked or owner).notify_new_request_email = True
    db.session.commit()
remind(D + timedelta(days=2))
check('Nach 2 Tagen: Glocke an die Verleih-Seite', bells(s1, T, 'owner') == 1, (bells(s1, T), bells(s1, T, 'owner')))
check('... und kein Bescheid an die Mieter:in', bells(s1, T, 'user') == 0, bells(s1, T, 'user'))
check('... Mail (Profil-Einstellung an) mit der Frist im Text', any(T in subj for _, subj in MAILS), MAILS)
remind(D + timedelta(days=2))
remind(D + timedelta(days=3))
remind(D + timedelta(days=7))
check('Je Stufe nur einmal (auch bei Wiederholung und spaeteren Tagen)', bells(s1, T) == 1, bells(s1, T))
with app.app_context():
    text = SystemNotification.query.filter(SystemNotification.title == T, SystemNotification.action_url == f'/handle/agreements/{s1}').first().body
check('Text nennt die Frist (letzter Antwort-Tag) und die Wartezeit', (D + timedelta(days=7)).strftime('%d.%m.%Y') in text and '2 Tagen' in text, text)

s2 = new_request(EQ)
setup(s2, created=utc(D), start=D + timedelta(days=1), end=D + timedelta(days=2))
remind(D)
check('Beginn morgen: am Tag der Anfrage keine Erinnerung', bells(s2, T) == 0)
remind(D + timedelta(days=1))
check('Beginn morgen: am Tag danach (Frist = heute) Erinnerung', bells(s2, T, 'owner') == 1, bells(s2, T))

s3 = new_request(EQ)
setup(s3, created=utc(D), start=D + timedelta(days=4), end=D + timedelta(days=5))
remind(D + timedelta(days=1))
check('Beginn in 4 Tagen: nach 1 Tag noch keine Erinnerung (Frist erst in 2 Tagen)', bells(s3, T, 'owner') == 0, bells(s3, T))
remind(D + timedelta(days=2))
check('Beginn in 4 Tagen: nach 2 Tagen Erinnerung', bells(s3, T, 'owner') == 1, bells(s3, T))

s4 = new_request(EQ)
setup(s4, created=utc(D - timedelta(days=10)), start=D + timedelta(days=20), end=D + timedelta(days=21))
remind(D)
check('Nach der Frist keine Erinnerung mehr (die Anfrage laeuft ab)', bells(s4, T) == 0, bells(s4, T))

# Mieter:in-Stufe: Zusage wartet auf die verbindliche Bestaetigung
s5 = new_request(EQ)
setup(s5, created=utc(D - timedelta(days=1)), start=D + timedelta(days=30), end=D + timedelta(days=31),
      owner_decision='accept', user_decision='created', owner_decided_at=utc(D + timedelta(days=1)),
      waiting_reminded_at=utc(D + timedelta(days=1), 3))   # Erinnerung aus der Stufe davor
R = 'Bitte bestätigen'
remind(D + timedelta(days=2))
check('Zusage: nach 1 Tag keine Erinnerung an die Mieter:in', bells(s5, R) == 0, bells(s5, R))
remind(D + timedelta(days=3))
check('Zusage: nach 2 Tagen Erinnerung an die Mieter:in (die Erinnerung der Stufe davor zaehlt nicht)', bells(s5, R, 'user') == 1, bells(s5, R))
check('... nicht an die Verleih-Seite', bells(s5, R, 'owner') == 0 and bells(s5, T) == 0, (bells(s5, R, 'owner'), bells(s5, T)))
remind(D + timedelta(days=4))
check('... nur einmal', bells(s5, R) == 1, bells(s5, R))

# ------------------------------------------------------------------------------------------------------------------
print('\n== F238: Ablauf ==')
X = 'Anfrage abgelaufen'
expire(D + timedelta(days=1))
check('Beginn morgen (s2): am Tag der Frist noch offen', state(s2)[0] == 'in-progress', state(s2))
with app.app_context():
    row = RentalAgreement.query.get(s4)
check('Alt-Anfrage (Frist vor 3 Tagen, s4): abgelaufen, beide informiert', row.agreement_status == 'expired' and bells(s4, X, 'user') == 1 and bells(s4, X, 'owner') == 1,
      (row.agreement_status, bells(s4, X)))
expire(D + timedelta(days=2))
check('Beginn morgen (s2): am Tag nach der Frist abgelaufen', state(s2)[0] == 'expired', state(s2))
check('Beginn in 4 Tagen (s3): noch offen (Frist in 1 Tag)', state(s3)[0] == 'in-progress', state(s3))
expire(D + timedelta(days=3))
check('Beginn in 4 Tagen (s3): am Tag der Frist noch offen', state(s3)[0] == 'in-progress', state(s3))
expire(D + timedelta(days=4))
check('Beginn in 4 Tagen (s3): am Tag nach der Frist abgelaufen', state(s3)[0] == 'expired', state(s3))
check('Anfrage mit Frist in 7 Tagen (s1) ist bis dahin offen', state(s1)[0] == 'in-progress', state(s1))
expire(D + timedelta(days=7))
check('... auch am letzten Tag der Frist noch offen', state(s1)[0] == 'in-progress', state(s1))
expire(D + timedelta(days=8))
check('Zusage (s5): am letzten Tag ihrer Frist noch offen', state(s5)[0] == 'in-progress', state(s5))
with app.app_context():
    row = RentalAgreement.query.get(s1)
    check('Nach der Frist: Status expired mit Zeitpunkt', row.agreement_status == 'expired' and row.expired_at is not None and row.updated_at >= row.expired_at,
          (row.agreement_status, row.expired_at))
check('... Glocke an die Mieter:in mit Hinweis auf Alternativen', bells(s1, X, 'user') == 1, bells(s1, X, 'user'))
check('... Glocke an die Verleih-Seite', bells(s1, X, 'owner') == 1, bells(s1, X, 'owner'))
with app.app_context():
    text = SystemNotification.query.filter(SystemNotification.title == X, SystemNotification.action_url == f'/handle/agreements/{s1}',
                                           SystemNotification.recipient_type == 'user').first().body
check('Text an die Mieter:in: nicht rechtzeitig geantwortet, Alternative', 'nicht auf deine Anfrage' in text and 'Alternative' in text, text)
expire(D + timedelta(days=9))
expire(D + timedelta(days=30))
check('Zweiter Lauf aendert nichts und meldet nichts doppelt', bells(s1, X) == 2, bells(s1, X))
check('Zusage (s5): nach der Frist abgelaufen, "Zusage abgelaufen" an beide Seiten',
      state(s5)[0] == 'expired' and bells(s5, 'Zusage abgelaufen', 'user') == 1 and bells(s5, 'Zusage abgelaufen', 'owner') == 1,
      (state(s5), bells(s5, 'Zusage abgelaufen')))

# Alt-Anfrage: still beenden (mehr als 14 Tage nach der Frist)
s6 = new_request(EQ)
setup(s6, created=utc(D - timedelta(days=60)), start=D - timedelta(days=30), end=D - timedelta(days=29))
expire(D)
check('Alt-Anfrage (Frist vor ueber 14 Tagen): beendet, aber ohne Meldung', state(s6)[0] == 'expired' and bells(s6, X) == 0, (state(s6), bells(s6, X)))
s7 = new_request(EQ)
setup(s7, created=utc(D - timedelta(days=10)), start=D + timedelta(days=30), end=D + timedelta(days=31))
expire(D)
check('Frist vor 3 Tagen: beendet MIT Meldung an beide', state(s7)[0] == 'expired' and bells(s7, X, 'user') == 1 and bells(s7, X, 'owner') == 1,
      (state(s7), bells(s7, X)))

# Mieter:in-Stufe: Ablauf
s8 = new_request(EQ)
setup(s8, created=utc(D - timedelta(days=20)), start=D + timedelta(days=60), end=D + timedelta(days=61),
      owner_decision='accept', user_decision='created', owner_decided_at=utc(D - timedelta(days=9)))
with app.app_context():
    db.session.add(RentalChange(agreement_id=s8, proposed_by='owner', new_start=day(70), new_end=day(71), status='pending'))
    pid = Project.query.first().id
    need = ProjectEquipment(project_id=pid, equipment_id=EQ, status='requested', for_dates='all', agreement_id=s8)
    db.session.add(need)
    db.session.commit()
    need_id = need.id
expire(D)
Z = 'Zusage abgelaufen'
check('Zusage nie bestaetigt: nach der Frist abgelaufen, beide Seiten informiert', state(s8)[0] == 'expired' and bells(s8, Z, 'user') == 1 and bells(s8, Z, 'owner') == 1,
      (state(s8), bells(s8, Z)))
with app.app_context():
    change = RentalChange.query.filter_by(agreement_id=s8).first()
    need = ProjectEquipment.query.get(need_id)
    check('Offener Aenderungsvorschlag wird zurueckgezogen', change.status == 'withdrawn' and change.decided_at is not None, change.status)
    check('Projekt-Bedarf ist wieder "gesucht" und ohne Ausleihe', need.status == 'needed' and need.agreement_id is None, (need.status, need.agreement_id))

# Bedingtes UPDATE: die Verleih-Seite hat kurz vorher zugesagt
s9 = new_request(EQ)
setup(s9, created=utc(D - timedelta(days=20)), start=D + timedelta(days=60), end=D + timedelta(days=61))
with app.app_context():
    stale = [(RentalAgreement.query.get(s9), 'owner', D - timedelta(days=20), D - timedelta(days=13))]
setup(s9, owner_decision='accept', owner_decided_at=utc(D))
orig = rx.waiting
rx.waiting = lambda: stale
try:
    expire(D)
finally:
    rx.waiting = orig
check('Zusage knapp vor dem Lauf: nichts wird abgelaufen (bedingtes UPDATE)', state(s9) == ('in-progress', 'accept', 'created'), state(s9))

# Andere Zustaende werden nie angefasst
check('Beide zugesagt/aktiv (a2) bleibt unberuehrt', state(a2)[0] == 'active', state(a2))
check('Abgelehnte (a1) bleibt abgelehnt', state(a1)[0] == 'Owner has DECLINED this agreement', state(a1))

# ------------------------------------------------------------------------------------------------------------------
print('\n== F238: abgelaufene Anfrage im Alltag ==')
r = call(max_, 'patch', f'/rental/agreements/{s1}', json={'owner_decision': 'accept'}, headers=mh)
check('Zusage zu abgelaufener Anfrage -> 409 "abgelaufen"', r.status_code == 409 and 'abgelaufen' in str(r.json) and state(s1)[0] == 'expired', (r.status_code, r.json))
r = call(anna, 'patch', f'/rental/agreements/{s1}', json={'user_decision': 'pending'}, headers=ah)
check('Auch die Mieter:in kann sie nicht wiederbeleben', r.status_code == 409 and state(s1)[0] == 'expired', (r.status_code, r.json))
with app.app_context():
    items = flow.attention_items([1], [ANNA])
check('Abgelaufene Anfrage steht in keiner "Du bist dran"-Liste', all(a.id not in (s1, s2, s3, s6, s7, s8) for _, a, _ in items),
      [(k, a.id) for k, a, _ in items])
with app.app_context():
    from core.retention import ended_at
    check('Aufbewahrung: abgelaufene Anfrage gilt als beendet', ended_at(RentalAgreement.query.get(s1)) is not None)
    from core.rental_flow import DECLINED_STATUSES
    check('expired steht in DECLINED_STATUSES (Duplikat-Pruefung, Projekt-Bedarf, Aufbewahrung)', 'expired' in DECLINED_STATUSES)
r = call(anna, 'post', '/direct/booking', headers=ah, json={'equipment_id': EQ, 'user_id': ANNA, 'rental_start_date': day(40), 'rental_end_date': day(41), 'quantity': 1})
check('Nach Ablauf kann dieselbe Person neu anfragen', r.status_code == 201, (r.status_code, r.json))
r = call(anna, 'delete', f'/rental/agreements/{s1}/user', headers=ah)
with app.app_context():
    gone = RentalAgreement.query.get(s1) is None
check('"Aus der Liste loeschen" geht (2xx) und meldet nichts als "zurueckgezogen"', r.status_code in (200, 204) and gone and
      bells(s1, 'Anfrage zurückgezogen') == 0, (r.status_code, r.get_data(as_text=True)[:120]))

# ------------------------------------------------------------------------------------------------------------------
print('\n== Einbindung ==')
src = inspect.getsource(maintenance.run_all_maintenance)
check('Nachtjob hat den Schritt "Anfragen ohne Antwort"', 'Anfragen ohne Antwort' in src and 'handle_waiting_requests' in src)
s10 = new_request(EQ)
setup(s10, created=utc(TODAY - timedelta(days=20)), start=TODAY + timedelta(days=20), end=TODAY + timedelta(days=21))
with app.app_context():
    failed = maintenance.run_all_maintenance()
check('Gesamter Nachtjob laeuft ohne fehlgeschlagenen Schritt', not failed, failed)
check('... und beendet die alte Anfrage', state(s10)[0] == 'expired', state(s10))
from core.admin_agreements import STATUS_TEXT  # noqa: E402
from core.data_export import AGREEMENT_FIELDS  # noqa: E402
check('Admin-Text fuer expired', STATUS_TEXT.get('expired', '').startswith('abgelaufen'), STATUS_TEXT.get('expired'))
check('Datenexport enthaelt expired_at', 'expired_at' in AGREEMENT_FIELDS)
with sqlite3.connect('instance/app.db') as conn:
    cols = {row[1] for row in conn.execute('PRAGMA table_info(agreements)')}
check('Spalten waiting_reminded_at und expired_at sind in der Datenbank', {'waiting_reminded_at', 'expired_at'} <= cols, cols)
labels = open('../client/src/utils/agreementLabels.js', encoding='utf-8').read()
panel = open('../client/src/RentalComponents/AgreementStatusPanel.jsx', encoding='utf-8').read()
cart = open('../client/src/CheckoutComponents/CartItem.jsx', encoding='utf-8').read()
check('Oberflaeche: Status-Text, Panel und Warenkorb kennen expired', "'expired'" in labels and "'expired'" in panel and "'expired'" in cart)

ok = all(results)
print(f"\n{sum(results)}/{len(results)} OK" if ok else f"\n{sum(results)}/{len(results)} -- FEHLER")
sys.exit(0 if ok else 1)
