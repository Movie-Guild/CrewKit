#!/usr/bin/env python3
"""Eingabe-Waechter und Randfall-Helfer (core/input_guard.py, core/inputs.py, core/names.py, ...; 4.11.2026). NUR LOKAL, sichert/stellt die DB wieder her.

Hintergrund: die Randfall-Sonde tools/fuzz_probe.py fand 233 Fehlerarten (Zahl statt Text, Liste statt Zahl, riesige Zahlen, Datum null ...). Diese Reihe haelt
die Gegenmassnahmen fest, damit sie nicht wieder verschwinden:
  - Nummern in Adressen nur bis 2**31-1 (404 statt 500)       - JSON-Grenzen (Tiefe, Laenge, Zahlen, NaN) -> 400, Vorrang der 413-Grenze
  - OverflowError / "Typ nicht unterstuetzt" an der DB -> 400, andere Fehler bleiben 500 (Programmfehler duerfen nicht verschwinden)
  - clean_text / mapping / number / parse_day, Namen kuerzen ("ß", leerer Nachname, Emoji)
  - Anmeldung und Passwort-Pruefung mit Zahl/Liste statt Text; Profil-PATCH mit falschem Typ; Datum null
  - Nachtjob: ein Fehler in einem Schritt stoppt die anderen nicht; Gaeste-Vorschau: Admin-Sperre wirkt sofort
Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/input_check.py
"""
import atexit
import os
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone

sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db'):
    sys.exit('Nur lokal im Ordner EquipMe/server/ ausfuehren.')
_backup = os.path.join(tempfile.mkdtemp(), 'app_backup.db')
with sqlite3.connect('instance/app.db') as _src, sqlite3.connect(_backup) as _bak:
    _src.backup(_bak)


def _restore():
    with sqlite3.connect(_backup) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')


atexit.register(_restore)

from app import app, db  # noqa: E402
from config import limiter  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from sqlalchemy import text as sql_text  # noqa: E402
from models import RentalAgreement, User  # noqa: E402

from core.inputs import BadInput, clean_text, mapping, number, parse_day  # noqa: E402
from core.names import initial_of, short_name  # noqa: E402

limiter.enabled = False
results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


# Testrouten VOR der ersten Anfrage (Flask erlaubt spaeter keine neuen Routen)
@app.route('/__t/overflow')
def _t_overflow():
    raise OverflowError('Python int too large to convert to SQLite INTEGER')


@app.route('/__t/bad_input')
def _t_bad_input():
    clean_text(5)


@app.route('/__t/db_list')
def _t_db_list():
    db.session.execute(sql_text('select :a'), {'a': [1, 2]})
    return 'x'


@app.route('/__t/attr')
def _t_attr():
    return (5).strip()   # Programmfehler: muss ein 500 bleiben (propagiert im Test)


@app.route('/__t/integrity')
def _t_integrity():
    db.session.execute(sql_text('insert into users (id) values (1)'))   # doppelte Nummer -> IntegrityError
    return 'x'


def client(kind=None, pid=None):
    c = app.test_client()
    headers = {}
    if kind:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
            headers = {'X-CSRF-TOKEN': get_csrf_token(tok)}
        c.set_cookie('access_token_cookie', tok)
    return c, headers


guest, _ = client()
anna, ah = client('user', 2)

print('\n== Nummern in Adressen ==')
for path in ('/equipment/2147483648', '/equipment/99999999999999999999', '/users/9223372036854775808/app_score', '/project/2147483648'):
    r = guest.get(path)
    check(f'GET {path}: 404 (nicht 500)', r.status_code == 404, r.status_code)
check('Grosse, aber gueltige Nummer 2147483647: 404 "nicht gefunden"', guest.get('/equipment/2147483647').status_code == 404)
check('Normale Nummer geht weiter', guest.get('/equipment/1').status_code in (200, 404))

print('\n== JSON-Grenzen (vor jeder Route) ==')
URL = '/analytics/event'


def event(data=None, raw=None):
    if raw is not None:
        return guest.post(URL, data=raw, content_type='application/json')
    return guest.post(URL, json=data)


deep = cur = {}
for _ in range(9):
    cur['a'] = {}
    cur = cur['a']
check('9 Ebenen tief -> 400 "Ungültige Eingabe"', event({'event_type': 'page_view', 'event_data': deep}).status_code == 400)
ok = {'event_type': 'page_view', 'event_data': {'a': {'b': {'c': 1}}}}
check('Normaler Inhalt geht (201)', event(ok).status_code == 201)
check('Zahl 10**30 -> 400', event({'event_type': 'page_view', 'event_data': 10 ** 30}).status_code == 400)
check('Zahl 2**53 geht noch (kein 400 durch den Waechter)', event({'event_type': 'page_view', 'event_data': 2 ** 53}).status_code != 400)
check('NaN im JSON -> 400', event(raw='{"event_type": "page_view", "event_data": NaN}').status_code == 400)
check('Infinity im JSON -> 400', event(raw='{"event_type": "page_view", "event_data": Infinity}').status_code == 400)
check('Text mit 60 001 Zeichen -> 400', event({'event_type': 'page_view', 'session_id': 'x' * 60001}).status_code == 400)
check('Text mit 60 000 Zeichen geht (nicht 400 durch den Waechter)', event({'event_type': 'page_view', 'session_id': 'x' * 60000}).status_code != 400)
check('Liste mit 5 001 Eintraegen -> 400', event({'event_type': 'page_view', 'event_data': [1] * 5001}).status_code == 400)
check('Feldname laenger als 100 Zeichen -> 400', event({'event_type': 'page_view', 'event_data': {'k' * 101: 1}}).status_code == 400)
check('JSON ueber 256 KB: die 413-Grenze der Sitzungs-Hooks hat Vorrang (nicht 400)', event({'event_type': 'page_view', 'event_data': ['x' * 4000] * 70}).status_code == 413)
check('Antwort ist ein JSON mit Fehlertext', event({'event_type': 'page_view', 'event_data': 10 ** 30}).json == {'error': 'Ungültige Eingabe'})
check('Lesende Anfrage (GET) wird nicht geprueft', guest.get('/equipment?search=' + 'x' * 70000).status_code in (200, 400, 404, 414, 431))
check('Listen als Inhalt: Typ einer Liste statt Text -> 400 statt 500', event({'event_type': ['a']}).status_code == 400)

print('\n== Fehler nur durch fremde Eingaben -> 400, Programmfehler bleiben 500 ==')
check('OverflowError -> 400', guest.get('/__t/overflow').status_code == 400)
check('BadInput (Zahl statt Text) -> 400', guest.get('/__t/bad_input').status_code == 400)
check('Liste an der Datenbank ("type list is not supported") -> 400', guest.get('/__t/db_list').status_code == 400)
try:
    guest.get('/__t/attr')
    raised = None
except Exception as exc:  # noqa: BLE001
    raised = type(exc).__name__
check('AttributeError (Programmfehler) wird NICHT versteckt: bleibt ein 500/Ausnahme', raised == 'AttributeError', raised)
try:
    guest.get('/__t/integrity')
    raised = None
except Exception as exc:  # noqa: BLE001
    raised = type(exc).__name__
    with app.app_context():
        db.session.rollback()
check('IntegrityError wird NICHT versteckt', raised == 'IntegrityError', raised)

def raises(fn, exc=BadInput):
    try:
        fn()
    except exc:
        return True
    except Exception:  # noqa: BLE001
        return False
    return False


print('\n== Helfer: clean_text, mapping, number, parse_day ==')
check('clean_text: None/leer/0/False/[]/{} -> ""', all(clean_text(v) == '' for v in (None, '', 0, False, [], {})))
check('clean_text: Text wird getrimmt', clean_text('  Hallo ') == 'Hallo')
for bad in (5, True, [1], {'a': 1}, 1.5):
    check(f'clean_text({bad!r}) -> BadInput', raises(lambda b=bad: clean_text(b)))
check('mapping: None/leer -> {}, Objekt bleibt', mapping(None) == {} and mapping({}) == {} and mapping({'a': 1}) == {'a': 1})
check('mapping: Zahl, Text, Liste mit Inhalt, True -> BadInput', all(raises(lambda b=b: mapping(b)) for b in (5, 'x', [1], True)))
check('number: "5" -> 5, None -> default, Grenzen, True/Text/NaN -> BadInput',
      number('5') == 5 and number(None, 3) == 3 and raises(lambda: number(99, hi=10)) and raises(lambda: number(True)) and raises(lambda: number('abc'))
      and raises(lambda: number(float('nan'))) and raises(lambda: number(float('inf'))))
check('parse_day: gueltig, getrimmt', str(parse_day(' 2026-11-04 ')) == '2026-11-04')
for bad in (None, 5, [], '', '2026-02-30', '04.11.2026', 'x' * 5000):
    check(f'parse_day({str(bad)[:12]!r}) -> BadInput (ist ein ValueError)', raises(lambda b=bad: parse_day(b), ValueError))

print('\n== Namen kuerzen ==')
check('"ß" bleibt "ß" (upper() waere "SS")', initial_of('ß') == 'ß')
check('Emoji bleibt ganz, Leerzeichen am Anfang egal', initial_of('  \U0001F600x') == '\U0001F600')
check('leer/None -> ""', initial_of('') == '' and initial_of(None) == '')
check('short_name: "Anna M.", ohne Nachname nur "Anna" (kein " ."), ohne Vorname "M."', short_name('Anna', 'Müller') == 'Anna M.' and short_name('Anna', '') == 'Anna'
      and short_name('', 'Müller') == 'M.')

print('\n== Anmeldung und Passwort mit falschem Typ ==')
for body in ({'email': 5, 'password': 'x'}, {'email': 'a@b.de', 'password': 5}, {'email': ['a'], 'password': {'p': 1}}, {'email': True, 'password': True}):
    r = guest.post('/login', json=body)
    check(f'/login {body}: 400 statt 500', r.status_code == 400, r.status_code)
with app.app_context():
    u = db.session.get(User, 2)
    check('User.authenticate(Zahl/Liste/Objekt) -> False (kein Absturz)', all(u.authenticate(v) is False for v in (5, [1], {'a': 1}, True, 1.5)))
    from core.sessions import confirm_identity
    out = confirm_identity(u, 'user', [1, 2])
    check('confirm_identity mit Liste als Inhalt: Fehlerantwort statt Ausnahme', isinstance(out, tuple) and out[1] == 400, out)
r = anna.post('/my/data-export', json=[1, 2], headers=ah)
check('/my/data-export mit Liste als Inhalt: 400', r.status_code == 400, r.status_code)
r = anna.post('/my/data-export', json={'password': 12345}, headers=ah)
check('/my/data-export mit Zahl als Passwort: 400', r.status_code == 400, r.status_code)

print('\n== Profil-PATCH mit falschem Typ ==')
with app.app_context():
    before = {k: getattr(db.session.get(User, 2), k) for k in ('lastName', 'city', 'active_radius', 'has_car')}
for body in ({'lastName': None}, {'city': ['x']}, {'city': {'a': 1}}, {'active_radius': [1]}, {'has_car': 'ja'}, {'profession': 12345}, {'available_from': 5},
             {'phone_visibility': ['public']}, {'bio': {'a': 1}}):
    r = anna.patch('/user/2', json=body, headers=ah)
    check(f'PATCH /user/2 {body}: kein 500', r.status_code in (200, 202, 400), r.status_code)
with app.app_context():
    now = db.session.get(User, 2)
    check('Nachname bleibt Pflicht (kein None), Stadt/Radius/Auto unveraendert',
          now.lastName == before['lastName'] and now.city == before['city'] and now.active_radius == before['active_radius'] and now.has_car == before['has_car'],
          {k: getattr(now, k) for k in before})
r = anna.patch('/user/2', json={'city': 'Essen', 'active_radius': '25', 'profession': 12345}, headers=ah)
with app.app_context():
    now = db.session.get(User, 2)
check('Normale Werte gehen weiter (Stadt, Radius als Text "25", Zahl als Beruf wird zu Text)', r.status_code in (200, 202) and now.city == 'Essen' and now.active_radius == 25
      and now.profession == '12345', (r.status_code, now.city, now.active_radius, now.profession))
r = anna.patch('/equipment_owner/2', json={'city': ['x']}, headers=ah)
check('PATCH /equipment_owner/<Nummer einer anderen Rolle>: keine Berechtigung (403), nie 500', r.status_code in (403, 404), r.status_code)
oc, oh = client('owner', 1)
for body in ({'lastName': None}, {'city': ['x']}, {'active_radius': {'a': 1}}, {'bio': 5}):
    r = oc.patch('/equipment_owner/1', json=body, headers=oh)
    check(f'PATCH /equipment_owner/1 {body}: kein 500', r.status_code in (200, 202, 400), r.status_code)

print('\n== Datum und Abfragen ==')
r = oc.post('/equipment/1/blocked-dates', json={'start_date': None, 'end_date': None}, headers=oh)
check('Sperrtage ohne Datum (null): 400 statt 500', r.status_code in (400, 403, 404), r.status_code)
r = oc.post('/equipment/1/blocked-dates', json={'start_date': 20261104, 'end_date': ['x']}, headers=oh)
check('Sperrtage mit Zahl/Liste als Datum: 400 statt 500', r.status_code in (400, 403, 404), r.status_code)
admin_c, admin_h = client('admin', 1)
for q in ('?days=abc', '?days=', '?days=-5', '?days=99999999999999999999', '?days=0'):
    r = admin_c.get('/admin/analytics' + q)
    check(f'GET /admin/analytics{q}: kein 500', r.status_code in (200, 400, 403), r.status_code)
r = admin_c.post('/admin/moderate', json={'kind': ['x'], 'action': {'a': 1}}, headers=admin_h)
check('/admin/moderate mit Liste/Objekt statt Text: 400', r.status_code == 400, r.status_code)
r = guest.post(URL, json={'event_type': ['page_view']})
check('/analytics/event mit Liste als Typ: 400', r.status_code == 400)
r = anna.post('/project/1/responsibility', json={'person': True, 'percent': 50}, headers=ah)
check('/project/<n>/responsibility mit person=true: kein 500', r.status_code in (400, 403, 404), r.status_code)

print('\n== Nachtjob: ein Fehler stoppt die anderen Schritte nicht ==')
import core.maintenance as maint  # noqa: E402

ran = []
orig = (maint.maintenance_user_inactivity, maint.maintenance_profile_reminders)


def _boom():
    raise ValueError('absichtlich (input_check)')


maint.maintenance_user_inactivity = _boom
maint.maintenance_profile_reminders = lambda: ran.append('Profil-Erinnerungen')
try:
    failed = maint.run_all_maintenance()
finally:
    maint.maintenance_user_inactivity, maint.maintenance_profile_reminders = orig
check('Schritt 2 scheitert -> gemeldet, Schritt 3 laeuft trotzdem', failed == ['Inaktive Konten'] and ran == ['Profil-Erinnerungen'], (failed, ran))
check('Ohne Fehler: leere Liste', maint.run_all_maintenance() == [])
from models import SystemNotification  # noqa: E402

with app.app_context():
    bell = SystemNotification.query.filter(SystemNotification.title.like('%Nachtjob: Schritte fehlgeschlagen%')).order_by(SystemNotification.id.desc()).first()
    admin_ids = [u.id for u in User.query.filter_by(is_super_admin=True).all()]
    check('Gescheiterter Schritt: Glocke an die Super-Admins mit dem Namen des Schritts', bell is not None and bell.recipient_id in admin_ids and 'Inaktive Konten' in bell.body,
          bell and bell.body)

print('\n== Gaeste-Vorschau: Admin-Sperre wirkt sofort ==')
import core.guest_preview as gp  # noqa: E402
from datetime import date  # noqa: E402

with app.app_context():
    u = db.session.get(User, 6)
    u.email_verified_at = u.email_verified_at or datetime.utcnow()
    u.is_account_locked, u.anonymized_at, u.deletion_requested_at, u.is_profile_active, u.is_admin = False, None, None, True, False
    u.date_of_birth, u.guest_preview_opt_in = date(1995, 5, 5), True
    first = u.firstName
    db.session.commit()
gp.clear_cache()
check('Vorher: Karte sichtbar', any(c['vorname'] == first for c in guest.get('/community/preview').json['mitglieder']))
with app.app_context():
    db.session.get(User, 6).is_account_locked = True
    db.session.commit()      # KEIN clear_cache() von Hand
check('Konto gesperrt (z. B. durch Admin): Karte sofort weg, ohne den Zwischenspeicher von Hand zu leeren',
      not any(c['vorname'] == first for c in guest.get('/community/preview').json['mitglieder']))
with app.app_context():
    u = db.session.get(User, 6)
    u.is_account_locked = False
    db.session.commit()
check('Entsperrt: Karte wieder da', any(c['vorname'] == first for c in guest.get('/community/preview').json['mitglieder']))
with app.app_context():
    u = db.session.get(User, 6)
    u.profession = 'Neuer Beruf'
    db.session.commit()
check('Aenderung am Profil (Beruf): sofort sichtbar', any(c.get('beruf') == 'Neuer Beruf' for c in guest.get('/community/preview').json['mitglieder']))

print('\n== E-Mail-Adressen: gleiche Adresse = gleicher Fingerabdruck, keine unsichtbaren Zeichen ==')
import unicodedata  # noqa: E402
from encryption import hmac_email  # noqa: E402
from core.email_change import is_valid_email, normalize_email  # noqa: E402

base = hmac_email('Kira@test.example')
check('Gross-/Kleinschreibung und Leerzeichen aendern den Fingerabdruck nicht', hmac_email('Kira@Test.EXAMPLE') == base and hmac_email('  Kira@test.example ') == base)
check('Umlaut als ein Zeichen oder als a + Trema (NFC/NFD) = dieselbe Adresse', hmac_email('Kärl@test.example') == hmac_email(unicodedata.normalize('NFD', 'Kärl@test.example')))
check('Vollbreite Buchstaben = dieselbe Adresse', hmac_email('ｋａｒｌ@test.example') == base)
check('Reines ASCII: Fingerabdruck wie vorher (bestehende Konten bleiben auffindbar)', hmac_email('Kira@Test.EXAMPLE') == hmac_email('Kira@test.example'))
for text, want in (('a@b.de', True), ('ä@ü.de', True), ('a@b', False), ('a b@c.de', False), ('a@b.de\u200b', False), ('a\u00a0@b.de', False),
                   ('a@b.de\u202e', False), ('x' * 250 + '@b.de', False), (5, False), (None, False)):
    check(f'is_valid_email({str(text)[:20]!r}) = {want}', is_valid_email(text) is want)
check('normalize_email: Vollbreite -> normal, Rand-Leerzeichen weg', normalize_email('  ｋａｒｌ@test.example ') == 'Kira@test.example')
r = guest.post('/users', json={'firstName': 'Z', 'lastName': 'W', 'email': 'zw@test.example\u200b', 'password': 'Kamera leihen 2027 Ruhr', 'date_of_birth': '1995-05-05',
                                'postal_code': '40213', 'accepted_terms': True, 'accepted_disclaimer': True, 'is_over_18_confirmed': True})
check('Registrierung mit unsichtbarem Zeichen in der Adresse: 400', r.status_code == 400, (r.status_code, r.json))

print('\n== Suche ohne Umlaut-Sorgen (core/textfold.py, client/src/utils/search.js) ==')
from core.textfold import contains, escape_like, fold  # noqa: E402
from models import Project  # noqa: E402

check('fold: Köln = Koeln = Koln = KÖLN, Straße = Strasse, ß/ss', len({fold(x) for x in ('Köln', 'Koeln', 'Koln', 'KÖLN', 'köln')}) == 1 and fold('Straße') == fold('Strasse'))
check('fold: None/leer/Zahl -> Text ohne Absturz', fold(None) == '' and fold('') == '' and fold(5) == '5')
check('escape_like: % _ \\ werden zu Text', escape_like('100%_a\\b') == '100\\%\\_a\\\\b')
with app.app_context():
    db.session.add(Project(title='Über den Dächern von Köln 100%', user_id=2, status='planning', privacy='public', is_published=True))
    db.session.add(Project(title='Hundertprozent', user_id=2, status='planning', privacy='public', is_published=True))
    db.session.commit()
    n = lambda term: Project.query.filter(contains(Project.title, term)).count()   # noqa: E731
    check('SQL: "ueber", "UBER", "über", "KOELN", "Dächern", "daechern" finden den Titel', all(n(t) == 1 for t in ('ueber', 'UBER', 'über', 'KOELN', 'Dächern', 'daechern')))
    check('SQL: "100%" ist ein Text (findet nur den Titel mit "100%"), "%" und "_" sind keine Platzhalter', n('100%') == 1 and n('%') == 1 and n('_') == 0)
    check('SQL: fold() auf NULL -> NULL, kein Absturz', db.session.execute(db.select(db.func.fold(None))).scalar() is None)
r = guest.get('/projects?search=ueber+den+daechern')
check('GET /projects?search=ueber den daechern findet "Über den Dächern" (Umlaut-Schreibweise egal)', r.status_code == 200 and any('Dächern' in (p.get('title') or '') for p in (r.json.get('items') if isinstance(r.json, dict) else r.json)), r.status_code)
r = guest.get('/projects?search=%25')
titles = [p.get('title') for p in (r.json.get('items') if isinstance(r.json, dict) else r.json)]
check('GET /projects?search=% liefert nur Titel mit einem echten "%"', r.status_code == 200 and all('%' in (t or '') for t in titles), titles[:3])
r = guest.get('/skills/search?q=KOSTUEM')
check('GET /skills/search?q=KOSTUEM findet "Kostüm & Make-up"', r.status_code == 200 and any('Kostüm' in x['name'] for x in r.json), r.json)
with app.app_context():
    db.session.get(User, 6).lastName = 'Müller'
    db.session.commit()
r = anna.get('/people/search?q=mueller', headers=ah)
check('Personen-Suche "mueller" findet "Müller"', r.status_code == 200 and any('ller' in (p.get('name') or '') for p in r.json), r.status_code)
r = anna.get('/people?q=muller')
body = r.json if isinstance(r.json, dict) else {}
check('Personen-Liste ?q=muller: kein Fehler', r.status_code == 200, r.status_code)

print('\n== Menge, Zeitraum, Betraege (Feld-Sonde tools/field_probe.py): gespeicherter Unsinn ==')
from datetime import date, timedelta  # noqa: E402
from models import Equipment as _Eq  # noqa: E402

with app.app_context():
    eq_id = _Eq.query.filter_by(owner_id=1, is_active=True, listing_type='equipment').first().id
day = lambda n: (date.today() + timedelta(days=n)).isoformat()   # noqa: E731
for qty, want in ((-1, 400), (0, 400), (True, 400), ('abc', 400), ([1], 400), (1.5, 400), (100000000, 400)):
    r = anna.post('/direct/booking', json={'equipment_id': eq_id, 'user_id': 2, 'rental_start_date': day(900 + abs(hash(str(qty))) % 50), 'rental_end_date': day(901 + abs(hash(str(qty))) % 50), 'quantity': qty}, headers=ah)
    check(f'Direktanfrage mit Menge {qty!r}: 400 (nie gespeichert, nie 500)', r.status_code == want, (r.status_code, r.json))
r = anna.post('/direct/booking', json={'equipment_id': True, 'user_id': 2, 'rental_start_date': day(950), 'rental_end_date': day(951), 'quantity': 1}, headers=ah)
check('equipment_id = true (gleich 1!) wird nicht als Nummer angenommen: 404', r.status_code == 404, (r.status_code, r.json))
r = anna.post('/direct/booking', json={'equipment_id': eq_id, 'user_id': 2, 'rental_start_date': day(2000), 'rental_end_date': day(2001), 'quantity': 1}, headers=ah)
check('Zeitraum in 5 Jahren: 400 "zu weit in der Zukunft"', r.status_code == 400 and 'weit' in (r.json or {}).get('error', ''), (r.status_code, r.json))
r = anna.post('/direct/booking', json={'equipment_id': eq_id, 'user_id': 2, 'rental_start_date': '9999-12-31', 'rental_end_date': '9999-12-31', 'quantity': 1}, headers=ah)
check('Zeitraum im Jahr 9999: 400, kein Serverfehler', r.status_code == 400, (r.status_code, r.json))
r = oc.post('/equipment', json={'name': 'Zustand-Liste', 'type': 'Kamera', 'state': 'Nordrhein-Westfalen', 'city': 'Köln', 'postal_code': '50667', 'owner_id': 1,
                                'totalQuantity': 1, 'availableQuantity': 1, 'availability_type': 'with_owner', 'condition_grade': ['A']}, headers=oh)
check('Anzeige mit Zustand als Liste: 400 statt Absturz', r.status_code == 400, (r.status_code, r.json))
cart = anna.post('/carts', json={'cart_name': 'Prüf', 'cart_status': 'active', 'user_id': 2}, headers=ah).json
r = anna.post(f"/cart/{cart['id']}", json={'equipment_id': eq_id, 'quantity': 1, 'rental_rate': ['daily'], 'rental_length': 1}, headers=ah)
check('Warenkorb mit Preisart als Liste: 400 statt Absturz', r.status_code == 400, (r.status_code, r.json))
project = anna.post('/projects', json={'title': 'Feld-Prüfung', 'user_id': 2}, headers=ah).json
pid = project.get('id') or project.get('project', {}).get('id')
for bad in ('1900-01-01', '9999-12-31', '2026-02-30'):
    r = anna.post(f'/project/{pid}/dates', json={'date': bad, 'label': 'x'}, headers=ah)
    check(f'Drehtag am {bad}: 400', r.status_code == 400, (r.status_code, r.json))
r = anna.post(f'/project/{pid}/expenses', json={'kind': 'expense', 'amount_cents': 500, 'title': 'x', 'paid_by': ['user:2'], 'split_among': ['user:2']}, headers=ah)
check('Ausgabe mit "wer hat bezahlt" als Liste: 400 statt Absturz', r.status_code == 400, (r.status_code, r.json))
r = anna.post(f'/project/{pid}/expenses', json={'kind': 'expense', 'amount_cents': 500, 'title': 'x', 'paid_by': 'user:2', 'split_among': [['user:2']]}, headers=ah)
check('Ausgabe mit verschachtelter Liste bei "aufteilen auf": 400 statt Absturz', r.status_code == 400, (r.status_code, r.json))
ag = anna.post('/direct/booking', json={'equipment_id': eq_id, 'user_id': 2, 'rental_start_date': day(980), 'rental_end_date': day(981), 'quantity': 1}, headers=ah).json
r = oc.post(f"/rental/agreements/{ag['id']}/discount", json={'amount_cents': 2 ** 31}, headers=oh)
check('Rabatt von 21 Millionen Euro: 400 (Obergrenze 100 000 €)', r.status_code == 400, (r.status_code, r.json))
r = oc.post(f"/rental/agreements/{ag['id']}/discount", json={'amount_cents': 5000}, headers=oh)
check('Rabatt von 50 €: geht', r.status_code in (200, 201), (r.status_code, r.json))

r = anna.patch('/user/2', json={'active_radius': '\u0663'}, headers=ah)   # arabische Ziffer 3
with app.app_context():
    radius = db.session.get(User, 2).active_radius
check('Umkreis mit arabischer Ziffer ("٣"): nicht als Text in der Zahl-Spalte gespeichert', r.status_code in (200, 202, 400) and (radius is None or isinstance(radius, int)), (r.status_code, radius))
r = anna.patch('/user/2', json={'active_radius': '30'}, headers=ah)
with app.app_context():
    radius = db.session.get(User, 2).active_radius
check('Umkreis "30" (Text aus dem Formular) wird als Zahl 30 gespeichert', r.status_code in (200, 202) and radius == 30 and isinstance(radius, int), (r.status_code, radius))

print('\n== Zustandsbericht: Checkliste, Notiz, Fotos, Einwand ==')
with app.app_context():
    ag_row = db.session.get(RentalAgreement, ag['id'])
    ag_row.agreement_status, ag_row.owner_decision, ag_row.user_decision = 'active', 'accept', 'accept'
    db.session.commit()
good = {'agreement_id': ag['id'], 'phase': 'pickup', 'checklist': [{'label': 'Äußerlich unbeschädigt', 'checked': True}], 'notes': 'Alles gut', 'photos': []}
check('Normaler Bericht geht (201)', anna.post('/condition-reports', json=good, headers=ah).status_code == 201)
for label, over in (('Checkliste als Text', {'checklist': 'alles ok'}), ('Checkliste mit Zahl als Eintrag', {'checklist': [1, 2]}), ('Eintrag ohne Haken-Wert', {'checklist': [{'label': 'x'}]}),
                    ('Haken als Text', {'checklist': [{'label': 'x', 'checked': 'ja'}]}), ('31 Punkte', {'checklist': [{'label': str(i), 'checked': True} for i in range(31)]}),
                    ('Notiz als Liste', {'notes': ['a']}), ('Notiz mit 2001 Zeichen', {'notes': 'x' * 2001}), ('11 Fotos', {'photos': [{'image_url': '/api/uploads/x.jpg'}] * 11})):
    r = anna.post('/condition-reports', json={**good, **over}, headers=ah)
    check(f'Bericht mit {label}: 400 (nicht gespeichert, kein 500)', r.status_code == 400, (r.status_code, r.json))
rep = anna.post('/condition-reports', json=good, headers=ah).json
with app.app_context():
    from models import ConditionReport as _CR
    _row = db.session.get(_CR, rep['id'])
    _row.created_by = 'owner'
    db.session.commit()
for label, body in (('ohne Text', {'action': 'dispute'}), ('mit Liste', {'action': 'dispute', 'dispute_notes': ['x']}), ('mit 1001 Zeichen', {'action': 'dispute', 'dispute_notes': 'x' * 1001})):
    r = anna.patch(f"/condition-reports/{rep['id']}", json=body, headers=ah)
    check(f'Einwand {label}: 400, Bericht bleibt unveraendert', r.status_code == 400, (r.status_code, r.json))
r = anna.patch(f"/condition-reports/{rep['id']}", json={'action': 'dispute', 'dispute_notes': 'Der Kratzer war schon da'}, headers=ah)
check('Einwand mit Begruendung: 200', r.status_code == 200 and r.json['status'] == 'disputed', (r.status_code, r.json))

print('\n== Aenderungsvorschlag (Menge/Zeitraum) ==')
with app.app_context():
    ag_row = db.session.get(RentalAgreement, ag['id'])
    ag_row.agreement_status, ag_row.owner_decision, ag_row.user_decision = 'in-progress', 'pending', 'created'
    ag_row.rental_start_date, ag_row.rental_end_date = day(990), day(991)
    db.session.commit()
for label, body in (('Menge 1.5', {'quantity': 1.5}), ('Menge true', {'quantity': True}), ('Menge als Liste', {'quantity': [2]}), ('Menge -1', {'quantity': -1}),
                    ('Start im Jahr 9999', {'start': '9999-01-01', 'end': '9999-01-02'}), ('Start in 5 Jahren', {'start': day(2000), 'end': day(2001)}),
                    ('Start als Zahl', {'start': 20261104, 'end': 5})):
    r = anna.post(f"/rental/agreements/{ag['id']}/changes", json=body, headers=ah)
    check(f'Aenderung mit {label}: 400 (kein 500, nichts gespeichert)', r.status_code == 400, (r.status_code, r.json))

print('\n== Bewertung: Eigenschaften mit falschem Typ ==')
with app.app_context():
    ag_row = db.session.get(RentalAgreement, ag['id'])
    ag_row.agreement_status = 'completed'
    db.session.commit()
for label, attrs in (('Zahl', 5), ('Liste in Liste', [['zuverlaessig']]), ('Objekt', {'zuverlaessig': 1}), ('Zahl in Liste', [1, 2])):
    r = anna.post('/review', json={'agreement_id': ag['id'], 'review_stars': 5, 'review_comment': 'Prima', 'attributes': attrs}, headers=ah)
    check(f'Bewertung mit Eigenschaften als {label}: kein 500', r.status_code in (201, 400, 409), (r.status_code, r.json))
    if r.status_code == 201:
        with app.app_context():
            from models import Review as _Rv
            _Rv.query.filter_by(agreement_id=ag['id']).delete()
            db.session.commit()

print('\n== Leihregeln bestaetigen (I27) ==')
from models import Organization  # noqa: E402

with app.app_context():
    org = Organization.query.filter_by(status='active').first()
    org.rules_mode, org.rules_json = 'custom', '{"booking_roles": ["student", "staff", "member", "external"], "lead_min_days": 0, "max_days": 30}'
    e2 = _Eq.query.filter_by(owner_id=1, is_active=True, listing_type='equipment').offset(1).first()
    e2.org_id, e2.org_visibility = org.id, 'public'
    db.session.commit()
    org_eq = e2.id
def book_rules(extra, n):
    return anna.post('/direct/booking', json={'equipment_id': org_eq, 'user_id': 2, 'rental_start_date': day(10 + n), 'rental_end_date': day(10 + n), 'quantity': 1, **extra}, headers=ah)
r = book_rules({}, 0)
check('Institutions-Geraet mit Regeln, ohne Haken: 400 + needs_rules (oder Regel-Verstoss der Institution)', r.status_code == 400 and (r.json.get('needs_rules') or 'Institution' in r.json.get('error', '') or 'Mitglieder' in r.json.get('error', '')), (r.status_code, r.json))
r = book_rules({'rules_accepted': 'ja'}, 1)
check('Haken als Text statt true: nicht angenommen', r.status_code == 400 and not (r.json or {}).get('id'), (r.status_code, r.json))
r = book_rules({'rules_accepted': True}, 2)
if r.status_code == 201:
    with app.app_context():
        stored = db.session.get(RentalAgreement, r.json['id']).rules_accepted_at
    check('Mit Haken (true): 201, Zeitpunkt gespeichert', stored is not None, stored)
else:
    check('Mit Haken (true): nicht an "needs_rules" gescheitert (andere Institutions-Regel moeglich)', not (r.json or {}).get('needs_rules'), (r.status_code, r.json))
r = anna.post('/direct/booking', json={'equipment_id': eq_id, 'user_id': 2, 'rental_start_date': day(130), 'rental_end_date': day(130), 'quantity': 1}, headers=ah)
check('Geraet ohne Institution: kein Haken noetig', r.status_code in (201, 409) and not (r.json or {}).get('needs_rules'), (r.status_code, r.json))

print('\n== Sonderziffern: Hochzahlen, arabische und Vollbreite-Ziffern (F198) ==')
# str.isdigit() und \\d sind auch bei "\u00b2" (Hochzahl), "\u0663" (arabisch) und "\uff13" (Vollbreite) wahr -- int() und hmac.compare_digest
# vertragen davon nicht alles (ValueError/TypeError -> 500). Jede Stelle, die "isdigit()" mit int() verband, ist hier festgehalten.
import time  # noqa: E402
from types import SimpleNamespace  # noqa: E402
from core import org_rules, project_fields, rental_flow, seo_pages, two_factor as tf  # noqa: E402
from core.listing_fields import PLZ_RE  # noqa: E402

SUP, ARAB, WIDE = '\u00b2', '\u0663', '\uff13'
with app.app_context():
    secret = tf.new_secret()
    now = time.time()
    good = tf.code_at(secret, now)
    wide_code = ''.join(chr(0xFF10 + int(ch)) for ch in good)
    arab_code = ''.join(chr(0x0660 + int(ch)) for ch in good)
    def safe_check(label, fn):   # ein Absturz soll als FAIL dieser Zeile erscheinen, nicht die ganze Reihe beenden
        try:
            check(label, fn())
        except Exception as exc:  # noqa: BLE001
            check(label, False, repr(exc))
    safe_check('2FA-Code: ASCII passt', lambda: tf.matching_step(secret, good, now=now) is not None)
    safe_check('2FA-Code: Vollbreite-Ziffern desselben Codes passen', lambda: tf.matching_step(secret, wide_code, now=now) == tf.matching_step(secret, good, now=now))
    safe_check('2FA-Code: arabische Ziffern desselben Codes passen', lambda: tf.matching_step(secret, arab_code, now=now) == tf.matching_step(secret, good, now=now))
    safe_check('2FA-Code: mit Leerzeichen/Bindestrich getrennt passt', lambda: tf.matching_step(secret, good[:3] + ' - ' + good[3:], now=now) is not None)
    for bad in (SUP * 6, ARAB * 6, WIDE * 6, 'ä' * 6, good[:3] + SUP + good[4:], '', None, 123456, ['1'], {'a': 1}, '\x00' * 6, '9' * 5000):
        try:
            res = tf.matching_step(secret, bad, now=now)
            check(f'2FA-Code {str(bad)[:12]!r}: kein Fehler, kein Treffer', res is None or bad == 123456, res)
        except Exception as exc:  # noqa: BLE001
            check(f'2FA-Code {str(bad)[:12]!r}: kein Fehler', False, repr(exc))

    for bad in (SUP, SUP * 3, ARAB, WIDE, '9' * 10, '9' * 5000, '', ' ', 'x', '1.5', '-1', True, False, None, 2.5, float('inf'), [], {}):
        try:
            check(f'org_rules._whole({str(bad)[:12]!r}) -> None, kein Fehler', org_rules._whole(bad) is None, org_rules._whole(bad))
        except Exception as exc:  # noqa: BLE001
            check(f'org_rules._whole({str(bad)[:12]!r}) -> None, kein Fehler', False, repr(exc))
    check('org_rules._whole: "12", " 12 ", 12, 12.0 -> 12', {org_rules._whole(v) for v in ('12', ' 12 ', 12, 12.0)} == {12})

    for bad in (SUP, ARAB, WIDE, ' 3', '3.0', '-3', True, 0, '0', 2 ** 40, '9' * 5000, [1], {'a': 1}):
        try:
            data, err = project_fields.clean_date({'date': '2026-12-01', 'location_id': bad})
            check(f'Drehtag location_id {str(bad)[:12]!r}: Fehlermeldung, kein 500', err and 'Drehort' in err, (data, err))
        except Exception as exc:  # noqa: BLE001
            check(f'Drehtag location_id {str(bad)[:12]!r}: Fehlermeldung, kein 500', False, repr(exc))
    check('Drehtag location_id "3" und 3 und leer gehen', all(project_fields.clean_date({'date': '2026-12-01', 'location_id': v})[1] is None for v in ('3', 3, None, '')))

    for plz, expected in (('40213', 'duesseldorf'), ('50667', 'koeln'), (SUP * 5, None), (ARAB * 5, None), ('٤٠٢١٣', None), ('', None), (None, None), ('4021', None)):
        try:
            check(f'seo_pages.city_of(PLZ {str(plz)[:6]!r}) -> {expected}', seo_pages.city_of(None, plz) == expected, seo_pages.city_of(None, plz))
        except Exception as exc:  # noqa: BLE001
            check(f'seo_pages.city_of(PLZ {str(plz)[:6]!r}) -> {expected}', False, repr(exc))

    for for_dates in ('all', '', None, '1,2,3', SUP, f'1,{SUP},{ARAB}, 2', 'x,,3', '9' * 5000, ' 1 , 2 '):
        try:
            rental_flow.need_dates(SimpleNamespace(project_id=-1, for_dates=for_dates))
            check(f'Bedarf-Drehtage for_dates={str(for_dates)[:12]!r}: kein Fehler', True)
        except Exception as exc:  # noqa: BLE001
            check(f'Bedarf-Drehtage for_dates={str(for_dates)[:12]!r}: kein Fehler', False, repr(exc))

check('PLZ-Muster (Anzeigen): "40213" ja, arabische/Vollbreite-Ziffern nein', PLZ_RE.match('40213') and not PLZ_RE.match('٤٠٢١٣') and not PLZ_RE.match(WIDE * 5))
max_c, maxh = client('owner', 4)
plz_body = {'name': 'Sonderziffern-Test', 'type': 'Kamera', 'make': 'T', 'model': 'X', 'description': 'x', 'state': 'NRW', 'city': 'Köln',
            'address': 'Teststr. 1', 'owner_id': 4, 'listing_type': 'equipment', 'totalQuantity': 1, 'availableQuantity': 1,
            'purchase_price': 100, 'purchase_year': 2022, 'condition_grade': 'B'}
r = max_c.post('/equipment', json={**plz_body, 'postal_code': '50667'}, headers=maxh)
check('Gegenprobe: Anzeige mit ASCII-PLZ wird angelegt (201)', r.status_code == 201, (r.status_code, r.json))
for plz in ('٤٠٢١٣', WIDE * 5, SUP * 5):
    r = max_c.post('/equipment', json={**plz_body, 'postal_code': plz}, headers=maxh)
    check(f'Anzeige mit PLZ {plz[:3]!r}... -> 400 "fuenfstellige PLZ"', r.status_code == 400 and 'PLZ' in str((r.json or {}).get('error')), (r.status_code, r.json))

with app.app_context():
    admin_id = User.query.filter_by(is_admin=True, anonymized_at=None).first().id
adm, adh = client('admin', admin_id)
from urllib.parse import quote  # noqa: E402   (Sonderzeichen in der Adresse immer %-kodiert: roh liest der Test-Client sie als Latin-1 und der Fehler faellt nicht auf)
for query in ('?target_id=' + quote(SUP), '?target_id=' + quote(ARAB), '?target_id=' + quote(WIDE), '?target_id=' + '9' * 5000, '?target_id=-1', '?target_id=1.5', '?target_id=%00', '?target_id=3'):
    r = adm.get('/admin/audit-log' + query)
    check(f'Admin-Protokoll {query[:30]}: 200, kein 500', r.status_code == 200, r.status_code)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
