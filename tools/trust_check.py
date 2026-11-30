#!/usr/bin/env python3
"""Vertrauen bei der Ausleihe, Paket 3 (7.11.2026): B4 Wert und Kaution festhalten, B5 Seriennummer, B6 Uebergabe-Code,
B7 ueberfaellige Rueckgabe, B8 Vertrauensleiter fuer neue Konten.
NUR LOKAL. Sichert die Datenbank vorher und stellt sie danach wieder her (auch nach einem Absturz).

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/trust_check.py
"""
import atexit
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
from core import handover, reminders, return_overdue, trust_level  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from models import (Collaboration, Equipment, IdentityVerification, RentalAgreement, Report, SystemNotification)  # noqa: E402
from sqlalchemy import text  # noqa: E402

limiter.enabled = False
results = []


def check(label, cond, detail=''):
    results.append(bool(cond))
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def client(role=None, pid=None):
    c = app.test_client()
    h = {}
    if role:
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


max_, mh = client('owner', 1)       # Max, Anbieter-Konto 1: besitzt die Pruef-Anzeigen
anna, ah = client('user', 2)
Kira, kh = client('user', 7)        # Ausweis geprueft (lokale DB)
jonas, jh = client('user', 9)
mia, mih = client('user', 10)
paul, ph = client('user', 11)
sara, sh = client('user', 12)
lena, lh = client('user', 6)
guest, _ = client()
ANNA, KIRA, JONAS, MIA, PAUL, SARA, LENA = 2, 7, 9, 10, 11, 12, 6


def day(n):
    return (date.today() + timedelta(days=n)).isoformat()


COUNTER = [0]
BASE = {'name': 'Vertrauens-Kamera', 'type': 'Kamera', 'state': 'Nordrhein-Westfalen', 'city': 'Köln', 'postal_code': '50667',
        'owner_id': 1, 'totalQuantity': 3, 'availableQuantity': 3, 'availability_type': 'freely_rentable'}


def make_listing(value=None, **extra):
    """Anzeige von Max; value = Zeitwert in Euro (direkt gesetzt, damit die Pruefung nicht von der Abschreibung abhaengt)."""
    COUNTER[0] += 1
    r = call(max_, 'post', '/equipment', json={**BASE, 'name': f'Vertrauens-Kamera {COUNTER[0]}', **extra}, headers=mh)
    eid = (r.json or {}).get('equipment', {}).get('id')
    if r.status_code != 201 or not eid:
        sys.exit(f'Anzeige anlegen schlug fehl: {r.status_code} {r.json}')
    call(max_, 'post', '/equipment/price', json={'equipment_id': eid, 'daily_rate': 10}, headers=mh)
    if value is not None:
        with app.app_context():
            Equipment.query.get(eid).estimated_value = value
            db.session.commit()
    return eid


def book(c, h, uid, eid, n, quantity=1):
    return call(c, 'post', '/direct/booking', headers=h, json={
        'equipment_id': eid, 'user_id': uid, 'rental_start_date': day(n), 'rental_end_date': day(n + 1), 'quantity': quantity})


def cart_add(c, h, uid, eid):
    cart = call(c, 'post', '/carts', json={'cart_name': 'Prüfkorb', 'cart_status': 'active', 'user_id': uid}, headers=h).json
    return call(c, 'post', f"/cart/{cart['id']}", headers=h, json={'equipment_id': eid, 'quantity': 1, 'rental_rate': 'daily', 'rental_length': 2})


def agreement_id(r):
    return (r.json or {}).get('id')


def make_active(renter, rh, uid, eid, n):
    """Anfrage -> Verleih-Seite sagt zu -> Mieter:in bestaetigt verbindlich (Beta ohne Zahlung: sofort 'active')."""
    r = book(renter, rh, uid, eid, n)
    ag = agreement_id(r)
    if r.status_code != 201 or not ag:
        sys.exit(f'Anfrage schlug fehl: {r.status_code} {r.json}')
    call(max_, 'patch', f'/rental/agreements/{ag}', json={'owner_decision': 'accept'}, headers=mh)
    r = call(renter, 'post', '/rental/agreements/confirm', json={'ids': [ag], 'terms_accepted': True}, headers=rh)
    if r.status_code != 200:
        sys.exit(f'Bestaetigen schlug fehl: {r.status_code} {r.json}')
    return ag


def row(ag):
    return RentalAgreement.query.get(ag)


print('\n== B4 Wert und Kaution festhalten ==')
EQ_A = make_listing(value=200)
AG = agreement_id(book(anna, ah, ANNA, EQ_A, 30))
pol = call(max_, 'get', f'/rental/policy?ids={AG}').json or {}
check('Vorschlag: Wert 200 € (Zeitwert), noch nichts festgehalten', pol.get('value_suggestion_cents') == 20000 and pol.get('agreed_value_cents') is None, pol)
for bad in ({'agreed_value': -1}, {'agreed_value': 'abc'}, {'agreed_value': [1]}, {'agreed_value': {'a': 1}}, {'agreed_value': True},
            {'agreed_value': 10 ** 12}, {'agreed_deposit': 'x'}, {'agreed_deposit': -5}, {'agreed_value': 100, 'agreed_deposit': 150},
            {'agreed_deposit': 500}):
    r = call(max_, 'patch', f'/rental/agreements/{AG}', json={'owner_decision': 'accept', **bad}, headers=mh)
    with app.app_context():
        a = row(AG)
        check(f'Zusagen mit {bad} -> 400, nichts gespeichert', r.status_code == 400 and a.owner_decision == 'pending' and a.agreed_value_cents is None,
              (r.status_code, r.json))
r = call(anna, 'patch', f'/rental/agreements/{AG}', json={'agreed_value': 1, 'agreed_deposit': 1}, headers=ah)
with app.app_context():
    check('die Mieter:in kann Wert und Kaution nicht setzen', row(AG).agreed_value_cents is None, r.status_code)
r = call(max_, 'patch', f'/rental/agreements/{AG}', json={'owner_decision': 'accept', 'agreed_value': 180, 'agreed_deposit': '25,5'.replace(',', '.')}, headers=mh)
d = r.json or {}
check('Zusagen mit Wert 180 € und Kaution 25,50 € -> 202, in Cent gespeichert, Zeitpunkt gesetzt',
      r.status_code == 202 and d.get('agreed_value_cents') == 18000 and d.get('agreed_deposit_cents') == 2550 and d.get('terms_set_at'), (r.status_code, d))
r = call(anna, 'patch', f'/rental/agreements/{AG}', json={'agreed_value': 1, 'agreed_deposit': 1}, headers=ah)
with app.app_context():
    check('auch nach der Zusage kann die Mieter:in Wert und Kaution nicht aendern', row(AG).agreed_value_cents == 18000 and row(AG).agreed_deposit_cents == 2550, r.status_code)
pol = call(anna, 'get', f'/rental/policy?ids={AG}').json or {}
check('die Mieter:in sieht Wert und Kaution in der Uebersicht', pol.get('agreed_value_cents') == 18000 and pol.get('agreed_deposit_cents') == 2550, pol)
r = call(max_, 'patch', f'/rental/agreements/{AG}', json={'agreed_value': 150}, headers=mh)
with app.app_context():
    check('vor der Bestaetigung der Mieter:in darf die Verleih-Seite noch aendern', r.status_code == 202 and row(AG).agreed_value_cents == 15000, (r.status_code, r.json))
r = call(anna, 'post', '/rental/agreements/confirm', json={'ids': [AG], 'terms_accepted': True}, headers=ah)
with app.app_context():
    a = row(AG)
    check('Mieter:in bestaetigt verbindlich: quittiert (terms_accepted_at), Ausleihe laeuft', r.status_code == 200 and a.terms_accepted_at and a.agreement_status == 'active',
          (r.status_code, a.agreement_status, a.terms_accepted_at))
r = call(max_, 'patch', f'/rental/agreements/{AG}', json={'agreed_value': 999}, headers=mh)
with app.app_context():
    check('nach der Bestaetigung eingefroren', r.status_code == 409 and row(AG).agreed_value_cents == 15000, (r.status_code, r.json))
AGF = agreement_id(book(anna, ah, ANNA, EQ_A, 32))
call(max_, 'patch', f'/rental/agreements/{AGF}', json={'owner_decision': 'accept', 'agreed_value': 100}, headers=mh)
with app.app_context():
    a = row(AGF)
    a.user_decision, a.agreement_status = 'accept', 'both-accepted'   # Zustand mit Online-Zahlung: beide haben zugesagt, noch nicht aktiv
    db.session.commit()
r = call(max_, 'patch', f'/rental/agreements/{AGF}', json={'agreed_value': 55}, headers=mh)
with app.app_context():
    check('beide haben zugesagt (vor "aktiv"): Wert eingefroren (409)', r.status_code == 409 and row(AGF).agreed_value_cents == 10000, (r.status_code, r.json))
AG3 = agreement_id(book(anna, ah, ANNA, EQ_A, 34))
r = call(max_, 'patch', f'/rental/agreements/{AG3}', json={'owner_decision': 'accept'}, headers=mh)
check('Zusagen ohne Angaben: Wert = Vorschlag (Zeitwert), Kaution offen', (r.json or {}).get('agreed_value_cents') == 20000 and (r.json or {}).get('agreed_deposit_cents') is None, r.json)
import core.instant as instant_mod  # noqa: E402
original_trusted = instant_mod.trusted_renter
instant_mod.trusted_renter = lambda uid: (True, None)
try:
    EQ_I = make_listing(value=150, instant_booking=True)
    r = book(paul, ph, PAUL, EQ_I, 40)
finally:
    instant_mod.trusted_renter = original_trusted
check('Sofort buchen haelt den Wert ebenfalls fest', (r.json or {}).get('owner_decision') == 'accept' and (r.json or {}).get('agreed_value_cents') == 15000, (r.status_code, r.json))

print('\n== B5 Seriennummer ==')
SERIAL = 'SN-4711-GEHEIM'
EQ_S = make_listing(value=100, serial_number=SERIAL)
with app.app_context():
    raw = db.session.execute(text('select serial_number from equipments where id = :i'), {'i': EQ_S}).scalar()
check('in der Datenbank verschluesselt (kein Klartext)', raw and SERIAL not in str(raw), raw)
check('Verwaltung sieht sie', (call(max_, 'get', f'/equipment/{EQ_S}').json or {}).get('serial_number') == SERIAL)
check('Gast sieht sie nicht', not (call(guest, 'get', f'/equipment/{EQ_S}').json or {}).get('serial_number'))
check('fremde Person sieht sie nicht', not (call(Kira, 'get', f'/equipment/{EQ_S}').json or {}).get('serial_number'))
listing = call(guest, 'get', '/equipment?per_page=300').json
items = listing if isinstance(listing, list) else (listing or {}).get('items', [])
check('die Liste enthaelt keine Seriennummer', not any(i.get('serial_number') for i in items) and SERIAL not in str(listing))
profile = call(guest, 'get', '/equipment_owner/1').json or {}
check('Anbieter-Profil (Gast) zeigt keine Seriennummer', SERIAL not in str(profile))
AGS = agreement_id(book(mia, mih, MIA, EQ_S, 44))
check('Anfrage allein reicht nicht: Mieter:in sieht sie noch nicht (Anzeige und Ausleihe)',
      not (call(mia, 'get', f'/equipment/{EQ_S}').json or {}).get('serial_number') and SERIAL not in str(call(mia, 'get', f'/rental/agreements/{AGS}').json))
call(max_, 'patch', f'/rental/agreements/{AGS}', json={'owner_decision': 'accept'}, headers=mh)
check('nach der Zusage sieht die Mieter:in sie (Anzeige und Ausleihe)',
      (call(mia, 'get', f'/equipment/{EQ_S}').json or {}).get('serial_number') == SERIAL and SERIAL in str(call(mia, 'get', f'/rental/agreements/{AGS}').json))
check('andere Mieter:innen sehen sie weiter nicht', not (call(Kira, 'get', f'/equipment/{EQ_S}').json or {}).get('serial_number'))
for bad in (['x'], {'a': 1}, 'x' * 121, True):
    r = call(max_, 'post', '/equipment', json={**BASE, 'name': 'Seriennummer-Test', 'serial_number': bad}, headers=mh)
    check(f'Seriennummer {str(bad)[:12]!r} -> 400', r.status_code == 400, (r.status_code, r.json))
r = call(max_, 'patch', f'/equipment/{EQ_S}', json={'serial_number': 'NEU-1'}, headers=mh)
check('Verwaltung kann sie aendern', r.status_code in (200, 202) and (call(max_, 'get', f'/equipment/{EQ_S}').json or {}).get('serial_number') == 'NEU-1')
check('fremde Person kann sie nicht aendern', call(Kira, 'patch', f'/equipment/{EQ_S}', json={'serial_number': 'X'}, headers=kh).status_code == 403)
export = call(max_, 'post', '/my/data-export', json={}, headers=mh)
check('Daten-Download kennt das Feld (Passwort fehlt -> 400/401/403, kein Absturz)', export.status_code in (400, 401, 403), export.status_code)

print('\n== B6 Uebergabe-Code ==')
EQ_H = make_listing(value=100)
AGH = make_active(anna, ah, ANNA, EQ_H, 50)
check('Gast -> 401', call(guest, 'get', f'/rental/agreements/{AGH}/handover-code').status_code == 401)
r = call(anna, 'get', f'/rental/agreements/{AGH}/handover-code')
code = (r.json or {}).get('code')
check('Mieter:in bekommt einen sechsstelligen Code', r.status_code == 200 and code and len(code) == 6 and code.isdigit() and r.headers.get('Cache-Control') == 'no-store', (r.status_code, r.json))
check('Code bleibt gleich', (call(anna, 'get', f'/rental/agreements/{AGH}/handover-code').json or {}).get('code') == code)
check('die Verleih-Seite sieht den Code nicht (403)', call(max_, 'get', f'/rental/agreements/{AGH}/handover-code').status_code == 403)
check('Fremde sehen den Code nicht (403)', call(Kira, 'get', f'/rental/agreements/{AGH}/handover-code').status_code == 403)
with app.app_context():
    check('der Code steht nirgends in der Ausleihe', code not in str(call(anna, 'get', f'/rental/agreements/{AGH}').json) and code not in str(call(max_, 'get', f'/rental/agreements/{AGH}').json))
qr = (r.json or {}).get('qr') or []
with app.app_context():
    want_qr, scan = handover.qr_rows(row(AGH)), handover.scan_url(row(AGH))
check('QR-Code kommt mit: quadratisch, nur 0/1, mindestens 21 x 21', len(qr) >= 21 and all(len(x) == len(qr) for x in qr) and set(''.join(qr)) <= {'0', '1'}, len(qr))
check('QR-Code gehoert zu dieser Ausleihe (gleiche Matrix wie aus Adresse + Code)', qr == want_qr)
check('Adresse im QR: Ausleih-Seite, Code im Fragment (#code=...), nie als Query', scan.endswith(f'/handle/agreements/{AGH}#code={code}') and '?' not in scan, scan)
check('Adresse mit Code steht nirgends sonst in der Ausleihe', scan not in str(call(anna, 'get', f'/rental/agreements/{AGH}').json))
EQ_H2 = make_listing(value=100)
AGH2 = make_active(anna, ah, ANNA, EQ_H2, 54)
with app.app_context():
    other_code = handover.code_for(row(AGH2))
    other_qr = handover.qr_rows(row(AGH2))
check('jede Ausleihe hat einen eigenen Code', other_code != code)
check('... und einen eigenen QR-Code', other_qr != qr)
for wrong in ('000000' if code != '000000' else '111111', [1], {'a': 1}, True, 'abc'):
    r = call(max_, 'post', f'/rental/agreements/{AGH}/handover', json={'code': wrong}, headers=mh)
    check(f'falscher Code {str(wrong)[:8]!r} -> 400 (nach 5 Versuchen 429)', r.status_code in (400, 429), (r.status_code, r.json))
with app.app_context():
    check('nach Fehlversuchen noch nicht uebergeben, Versuche gezaehlt', row(AGH).handed_over_at is None and (row(AGH).handover_code_tries or 0) >= 5,
          (row(AGH).handed_over_at, row(AGH).handover_code_tries))
for _ in range(6):
    call(max_, 'post', f'/rental/agreements/{AGH}/handover', json={'code': '999999' if code != '999999' else '888888'}, headers=mh)
r = call(max_, 'post', f'/rental/agreements/{AGH}/handover', json={'code': code}, headers=mh)
check('nach 5 Fehlversuchen gesperrt (429), auch mit richtigem Code', r.status_code == 429, (r.status_code, r.json))
r = call(max_, 'post', f'/rental/agreements/{AGH}/handover', json={}, headers=mh)
with app.app_context():
    a = row(AGH)
    check('ohne Code geht die Uebergabe weiter (nicht verifiziert)', r.status_code == 200 and a.handed_over_at and a.handover_verified is None, (r.status_code, a.handover_verified))
r = call(anna, 'get', f'/rental/agreements/{AGH}/handover-code')
check('nach der Uebergabe gibt es keinen Code mehr (409)', r.status_code == 409, r.status_code)
for given, label in ((None, 'richtiger Code'), (None, 'mit Leerzeichen'), (None, 'als Zahl')):
    ag = make_active(anna, ah, ANNA, make_listing(value=100), 60 + COUNTER[0] * 3)
    with app.app_context():
        real = handover.code_for(row(ag))
    sent = {'richtiger Code': real, 'mit Leerzeichen': f'{real[:3]} {real[3:]}', 'als Zahl': int(real)}[label]
    r = call(max_, 'post', f'/rental/agreements/{ag}/handover', json={'code': sent}, headers=mh)
    with app.app_context():
        a = row(ag)
        check(f'Code {label} -> uebergeben und verifiziert', r.status_code == 200 and a.handover_verified is True and a.handed_over_by == 'owner', (r.status_code, r.json))
ag = make_active(anna, ah, ANNA, make_listing(value=100), 80)
r = call(anna, 'post', f'/rental/agreements/{ag}/handover', json={'code': '123456'}, headers=ah)
with app.app_context():
    check('die Mieter:in bestaetigt ohne Code (Code der anderen Seite zaehlt nicht)', r.status_code == 200 and row(ag).handover_verified is None, (r.status_code, row(ag).handover_verified))

print('\n== B7 Ueberfaellige Rueckgabe ==')


def set_dates(ag, start_back, end_back, handed=True):
    with app.app_context():
        a = row(ag)
        a.rental_start_date = (date.today() - timedelta(days=start_back)).isoformat()
        a.rental_end_date = (date.today() - timedelta(days=end_back)).isoformat()
        a.handed_over_at = datetime.utcnow() if handed else None
        db.session.commit()


AGO = make_active(anna, ah, ANNA, make_listing(value=100), 90)
set_dates(AGO, 3, 0)
with app.app_context():
    check('Rueckgabetag selbst ist noch nicht ueberfaellig', return_overdue.days_late(row(AGO)) == 0 and not return_overdue.is_overdue(row(AGO)))
r = call(max_, 'post', f'/rental/agreements/{AGO}/overdue', json={}, headers=mh)
check('am letzten Tag melden -> 409', r.status_code == 409, (r.status_code, r.json))
set_dates(AGO, 4, 1)
with app.app_context():
    check('einen Tag nach dem Ende ueberfaellig', return_overdue.days_late(row(AGO)) == 1 and return_overdue.is_overdue(row(AGO)))
check('die Mieter:in kann nicht melden (403)', call(anna, 'post', f'/rental/agreements/{AGO}/overdue', json={}, headers=ah).status_code == 403)
check('Fremde koennen nicht melden (403)', call(Kira, 'post', f'/rental/agreements/{AGO}/overdue', json={}, headers=kh).status_code == 403)
check('Gast -> 401', call(guest, 'post', f'/rental/agreements/{AGO}/overdue', json={}).status_code == 401)
with app.app_context():
    before_reports = Report.query.filter_by(category='overdue_return').count()
    before_notes = SystemNotification.query.filter_by(recipient_id=ANNA, recipient_type='user', title='⏰ Rückgabe überfällig').count()
r = call(max_, 'post', f'/rental/agreements/{AGO}/overdue', json={}, headers=mh)
with app.app_context():
    a = row(AGO)
    reports = Report.query.filter_by(category='overdue_return').all()
    notes = SystemNotification.query.filter_by(recipient_id=ANNA, recipient_type='user', title='⏰ Rückgabe überfällig').count()
    check('Verleih-Seite meldet: Zeitpunkt, Pünktlichkeit negativ, Fall fuer die Admins, Glocke an die Mieter:in',
          r.status_code == 200 and a.overdue_reported_at and a.return_on_time is False and len(reports) == before_reports + 1
          and reports[-1].reported_agreement_id == AGO and reports[-1].reported_user_id == ANNA and notes == before_notes + 1,
          (r.status_code, r.json, len(reports), notes))
r = call(max_, 'post', f'/rental/agreements/{AGO}/overdue', json={}, headers=mh)
check('zweite Meldung -> 409', r.status_code == 409, r.status_code)
rel = call(max_, 'get', '/reliability/user/2').json or {}
check('zaehlt in der Zuverlaessigkeit (Pünktlichkeit der Mieter:in, mit Eintrag)', any(e.get('agreement_id') == AGO for e in rel.get('events', [])) or (rel.get('as_renter') or {}).get('punctual'), rel.get('events'))
AGN = make_active(anna, ah, ANNA, make_listing(value=100), 94)
set_dates(AGN, 4, 1, handed=False)
r = call(max_, 'post', f'/rental/agreements/{AGN}/overdue', json={}, headers=mh)
check('ohne vermerkte Uebergabe -> 409 mit Hinweis', r.status_code == 409 and 'Übergabe' in (r.json or {}).get('error', ''), (r.status_code, r.json))
AGD = make_active(anna, ah, ANNA, make_listing(value=100), 98)
set_dates(AGD, 4, 1)
with app.app_context():
    a = row(AGD)
    a.user_return_confirmed = a.owner_return_confirmed = True
    db.session.commit()
r = call(max_, 'post', f'/rental/agreements/{AGD}/overdue', json={}, headers=mh)
check('schon zurueckgegeben -> 409', r.status_code == 409, r.status_code)

print('\n== B7 Erinnerungen am Rueckgabetag und danach ==')
AGR = make_active(anna, ah, ANNA, make_listing(value=100), 102)
set_dates(AGR, 3, 0)
end_day = date.today()
with app.app_context():
    def notes(title):
        return SystemNotification.query.filter(SystemNotification.title == title).count()
    n0 = notes('Heute: Rückgabe')
    sent = reminders.send_return_reminders(today=end_day, log=lambda *a: None)
    n1 = notes('Heute: Rückgabe')
    again = reminders.send_return_reminders(today=end_day, log=lambda *a: None)
    check('am Rueckgabetag: je eine Erinnerung an beide, nur einmal', sent >= 1 and n1 - n0 == 2 and again == 0, (sent, n1 - n0, again))
    o0 = notes('Rückgabe überfällig?')
    s2 = reminders.send_return_reminders(today=end_day + timedelta(days=1), log=lambda *a: None)
    o1 = notes('Rückgabe überfällig?')
    s3 = reminders.send_return_reminders(today=end_day + timedelta(days=1), log=lambda *a: None)
    check('am Tag danach: „Rückgabe überfällig?“ an beide, nur einmal', s2 >= 1 and o1 - o0 == 2 and s3 == 0, (s2, o1 - o0, s3))
AGR2 = make_active(anna, ah, ANNA, make_listing(value=100), 106)
set_dates(AGR2, 40, 30)
with app.app_context():
    o0 = notes('Rückgabe überfällig?')
    reminders.send_return_reminders(today=date.today(), log=lambda *a: None)
    check('lange haengende Alt-Ausleihe (30 Tage) loest keine Mail mehr aus', notes('Rückgabe überfällig?') == o0, (notes('Rückgabe überfällig?'), o0))
AGR3 = make_active(anna, ah, ANNA, make_listing(value=100), 110)
set_dates(AGR3, 3, 0)
with app.app_context():
    a = row(AGR3)
    a.user_return_confirmed = a.owner_return_confirmed = True
    db.session.commit()
    h0 = notes('Heute: Rückgabe')
    reminders.send_return_reminders(today=date.today(), log=lambda *a: None)
    check('schon zurueckgegebene Ausleihe bekommt keine Erinnerung', notes('Heute: Rückgabe') == h0)

print('\n== B8 Vertrauensleiter ==')
# Teststufen: alle Test-Konten sind „Neu“, solange nichts anderes gesetzt ist (feste Schwellen statt der Daten der lokalen Datenbank)
real_levels = trust_level.LEVELS
trust_level.LEVELS = (
    {'stage': 0, 'name': 'Neu', 'min_completed': 0, 'limit_eur': 300},
    {'stage': 1, 'name': 'Dabei', 'min_completed': 1000, 'limit_eur': 1000},
    {'stage': 2, 'name': 'Bewährt', 'min_completed': 2000, 'limit_eur': None},
)
EQ_CHEAP = make_listing(value=250)
EQ_MID = make_listing(value=800)
EQ_BIG = make_listing(value=2500)
EQ_NOVALUE = make_listing(value=0)
r = book(lena, lh, LENA, EQ_CHEAP, 120)
check('Neu: 250 € gehen (201)', r.status_code == 201, (r.status_code, r.json))
r = book(lena, lh, LENA, EQ_MID, 122)
check('Neu: 800 € -> 400 mit Grenze und Weg nach oben', r.status_code == 400 and 'Grenze' in (r.json or {}).get('error', '') and '300' in r.json['error'], (r.status_code, r.json))
r = book(lena, lh, LENA, EQ_MID, 124, quantity=1)
check('dieselbe Anzeige in der Menge 2 (Wert 2 x 150): Wert x Menge zaehlt', book(lena, lh, LENA, EQ_CHEAP, 126, quantity=2).status_code == 400, 'Menge 2 von 250 € = 500 €')
r = cart_add(lena, lh, LENA, EQ_MID)
check('Neu: Korb-Position 800 € -> 403', r.status_code == 403 and 'Grenze' in (r.json or {}).get('error', ''), (r.status_code, r.json))
pr = call(lena, 'post', '/projects', json={'title': 'Prüf-Dreh Stufe', 'user_id': LENA, 'status': 'planning'}, headers=lh).json or {}
call(lena, 'post', f"/project/{pr.get('id')}/dates", json={'date': day(130)}, headers=lh)
pe = (call(lena, 'post', f"/project/{pr.get('id')}/equipment", json={'equipment_id': EQ_MID}, headers=lh).json or {}).get('id')
r = call(lena, 'post', f"/project/{pr.get('id')}/equipment/{pe}/request", json={}, headers=lh)
check('Neu: Projekt-Bedarf 800 € -> 400 mit Grenze', r.status_code == 400 and 'Grenze' in (r.json or {}).get('error', ''), (r.status_code, r.json))
r = book(lena, lh, LENA, EQ_NOVALUE, 132)
check('Geraet ohne Wertangabe: keine Grenze (201)', r.status_code == 201, (r.status_code, r.json))
EQ_ST = make_listing(value=9000, listing_type='studio', type='Studio')
r = call(lena, 'post', '/direct/booking', headers=lh, json={'equipment_id': EQ_ST, 'user_id': LENA, 'rental_start_date': day(134), 'rental_end_date': day(135), 'quantity': 1})
check('Studio/Drehort: keine Wertgrenze', 'Grenze' not in (r.json or {}).get('error', ''), (r.status_code, r.json))
gate = (call(lena, 'get', f'/equipment/{EQ_MID}').json or {}).get('request_gate') or {}
check('Detail: reason "level", Stufe "Neu", Grenze 300', gate.get('allowed') is False and gate.get('reason') == 'level' and (gate.get('level') or {}).get('limit_eur') == 300
      and (gate.get('level') or {}).get('name') == 'Neu', gate)
gate = (call(lena, 'get', f'/equipment/{EQ_CHEAP}').json or {}).get('request_gate') or {}
check('Detail kleiner Wert: erlaubt, keine Stufen-Abfrage (kein "level")', gate.get('allowed') is True and 'level' not in gate, gate)
check('Detail (Gast): keine Stufe', 'level' not in ((call(guest, 'get', f'/equipment/{EQ_MID}').json or {}).get('request_gate') or {}))
me = call(lena, 'get', '/my/trust-level').json or {}
check('Eigene Stufe: Name, Grenze, naechster Schritt, alle Stufen', me.get('name') == 'Neu' and me.get('limit_eur') == 300 and me.get('next') and len(me.get('levels', [])) == 3, me)
check('Eigene Stufe: Gast -> 401', call(guest, 'get', '/my/trust-level').status_code == 401)
with app.app_context():   # eine Verbindung zu Max: Bekannte sind ausgenommen
    db.session.add(Collaboration(requester_type='user', requester_id=LENA, target_type='owner', target_id=1, status='accepted'))
    db.session.commit()
r = book(lena, lh, LENA, EQ_MID, 140)
check('Bekannte der Verleih-Seite: keine Grenze (201)', r.status_code == 201, (r.status_code, r.json))
r = book(sara, sh, SARA, EQ_MID, 142)
check('Sara (fremd, Neu): 800 € -> 400', r.status_code == 400, (r.status_code, r.json))
with app.app_context():
    now = datetime.utcnow()
    db.session.add(IdentityVerification(person_type='user', person_id=SARA, method='in_person', status='verified', verified_at=now, expires_at=now + timedelta(days=300)))
    db.session.commit()
r = book(sara, sh, SARA, EQ_BIG, 144)
check('Ausweis geprueft: keine Grenze (2.500 € -> 201)', r.status_code == 201, (r.status_code, r.json))
import core.reliability as reliability_mod  # noqa: E402
original_reliability = reliability_mod.reliability
reliability_mod.reliability = lambda keys, scope='full': {**original_reliability(keys, scope), 'as_renter': {**(original_reliability(keys, scope).get('as_renter') or {}), 'damages': 1}}
try:
    r = book(sara, sh, SARA, EQ_BIG, 146)
    with app.app_context():
        lvl = trust_level.level_for_keys({('user', SARA)})
finally:
    reliability_mod.reliability = original_reliability
check('bestaetigter Schaden: der Ausweis hebt die Grenze nicht auf (2.500 € -> 400, Hinweis nennt die Schaeden)',
      r.status_code == 400 and lvl['stage'] == 0 and lvl['verified'] is True and 'Schäden' in (lvl['next'] or ''), (r.status_code, lvl))
trust_level.LEVELS = real_levels
check('echte Stufen: Neu 300 €, Dabei 1.000 €, Bewährt ohne Grenze', [(l['name'], l['limit_eur']) for l in real_levels] == [('Neu', 300), ('Dabei', 1000), ('Bewährt', None)], real_levels)
original_completed = trust_level.completed_as_renter
try:
    for count, stage in ((0, 0), (1, 1), (2, 1), (3, 2), (10, 2)):
        trust_level.completed_as_renter = lambda keys, n=count: n
        with app.app_context():
            lvl = trust_level.level_for_keys({('user', MIA)})
        check(f'{count} abgeschlossene Ausleihen -> Stufe {stage}', lvl['stage'] == stage and lvl['verified'] is False and lvl['damages'] == 0, lvl)
    trust_level.completed_as_renter = lambda keys: 1
    r = book(mia, mih, MIA, EQ_MID, 160)
    check('Dabei (1 abgeschlossene): 800 € gehen (201)', r.status_code == 201, (r.status_code, r.json))
    r = book(mia, mih, MIA, EQ_BIG, 162)
    check('Dabei: 2.500 € -> 400 mit Grenze 1.000 € und Weg nach oben', r.status_code == 400 and '1.000' in (r.json or {}).get('error', '') and 'Ausleihe' in r.json['error'], (r.status_code, r.json))
    trust_level.completed_as_renter = lambda keys: 5
    reliability_mod.reliability = lambda keys, scope='full': {**original_reliability(keys, scope), 'as_renter': {**(original_reliability(keys, scope).get('as_renter') or {}), 'damages': 2}}
    try:
        with app.app_context():
            capped = trust_level.level_for_keys({('user', MIA)})
        r = book(mia, mih, MIA, EQ_BIG, 163)
    finally:
        reliability_mod.reliability = original_reliability
    check('Schaden deckelt auch bei vielen Ausleihen bei "Dabei" (5 Ausleihen, 2 Schaeden: 2.500 € -> 400)',
          capped['stage'] == 1 and capped['limit_eur'] == 1000 and r.status_code == 400, (capped, r.status_code, r.json))
    trust_level.completed_as_renter = lambda keys: 3
    r = book(mia, mih, MIA, EQ_BIG, 164)
    check('Bewährt (3 abgeschlossene): 2.500 € gehen (201)', r.status_code == 201, (r.status_code, r.json))
finally:
    trust_level.completed_as_renter = original_completed

print('\n== Vertrauens-Karte zeigt die Stufe ==')
card = call(max_, 'get', '/trust-card/user/12').json or {}
check('Karte (nach einer Anfrage miteinander): Stufe steht drin', (card.get('level') or {}).get('name') in ('Neu', 'Dabei', 'Bewährt'), card)

ok = all(results)
print(f"\n{sum(results)}/{len(results)} OK" if ok else f"\n{sum(results)}/{len(results)} -- FEHLER")
sys.exit(0 if ok else 1)
