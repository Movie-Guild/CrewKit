#!/usr/bin/env python3
"""Feld-Sonde (4.11.2026): nimmt GUELTIGE Anfragen an wichtigen Wegen und verfaelscht je EIN Feld mit boesen Werten (ergaenzt fuzz_probe.py, der nur
Serverfehler findet und bei "alle Felder gleichzeitig kaputt" nie bis zur eigentlichen Pruefung kommt).
Zwei Arten von Funden:
  ABSTURZ    Ausnahme/500 (z. B. Menge "3" als Text -> TypeError)
  UNSINN     die Antwort ist 2xx, aber gespeichert wurde ein Wert, der nicht stimmen kann (Menge -1, Enddatum vor Beginn, Betrag < 0, Jahr 9999 ...)
             -- geprueft ueber ein Auslesen des Gespeicherten (Orakel je Weg)
Wege: Direktanfrage, Warenkorb-Position, Anzeige anlegen, Drehtag anlegen, Projekt-Ausgabe, Rabatt der Verleiherin, Profil aendern, Sperrtage, Projekt aendern,
      Zustandsbericht, Einwand; (6.11.2026) Nachricht senden, Mehrfachauswahl, Anfrage beantworten, Blockieren, Bewertung abgeben/aendern, Drehort-Erfahrung,
      Projekt-Kanal, Kanal-Mitglied, Chat-Nachricht, Team einladen/aendern (Rechte), Crew-Bedarf, Aenderung der Ausleihe vorschlagen/beantworten, Ausleih-Nachricht.
      Kollaboration anfragen, Verantwortung vorschlagen (verschachtelt: person.id), Aufgabe anlegen/aendern, Bewerbung auf Rolle/Bedarf, Projekt anlegen, Ausruestungs-Bedarf.
      Melden (Person, Anzeige, Inhalt).
      (6.11.2026, I37) Kontaktformular (Gast, angemeldet), Feedback, Statistik-Ereignis, CSP-Meldung, Institution bewerben/aendern/Regeln/Mitglied/Domain/Lizenz/beitreten,
      Fall-Notiz, Bewerbung/Sperre/Uebertragung/Lizenz entscheiden (Admin).
      (7.11.2026) Gast-Wege: Registrierung (Erwachsene, 14-17 Jahre), Passwort vergessen/zuruecksetzen, Bestaetigung erneut senden, Domain-Suche, Anmeldung, Eltern-Zustimmung.
Weitere Funde: BLIND = ein Weg, bei dem KEIN Aufruf durchkam (die Grundanfrage ist ungueltig, die Sonde prueft dann nichts); AUFRAEUMEN = das Zuruecksetzen scheiterte.
NUR LOKAL. Netz gesperrt. Datenbank wird gesichert und am Ende wiederhergestellt. Exit 1 bei einem Fund.
Aufruf (im Ordner EquipMe/server/):  ./venv311/bin/python ../tools/field_probe.py
Schnell, nur ein Teil (Name enthaelt den Text):  FIELD_PROBE_NUR=Admin ./venv311/bin/python ../tools/field_probe.py
"""
import atexit
import logging
import warnings
import os
import socket
import sqlite3
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone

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


def _no_network(*args, **kwargs):
    raise OSError('Netz gesperrt (field_probe)')


socket.getaddrinfo = _no_network
socket.create_connection = _no_network

from app import app, db  # noqa: E402
from config import limiter  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from core.rental_flow import local_day  # noqa: E402
from models import CartItem, Equipment, EquipmentStatus, Project, ProjectDate, ProjectExpense, RentalAgreement  # noqa: E402

limiter.enabled = False
logging.disable(logging.CRITICAL)
warnings.simplefilter('ignore')   # Query.get() meldet sich je Aufruf als veraltet -- das Rauschen verdeckt die Funde
ANNA, MAX_OWNER = 2, 1

NASTY = [None, '', ' ', 0, -1, -2 ** 31, 2 ** 31, 2 ** 53, 2 ** 63, -2 ** 63 - 1, 1.5, -0.5, True, False, [], {}, [1], {'a': 1}, 'x' * 600, 'abc', '3', '-1', '1e9', '٣',
         '\u0000', '<b>x</b>', "' OR 1=1 --", '0000-00-00', '2026-02-30', '1900-01-01', '9999-12-31', '25:99', '24:00', '-5:30', '2026-11-04T25:00:00Z',
         'nan', 'inf', '-inf', 'Infinity']   # float() besteht diese Texte (F239, 2026-11-21)


def client(kind, pid, super_admin=False):
    c = app.test_client()
    with app.app_context():
        tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': super_admin},
                                  additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        headers = {'X-CSRF-TOKEN': get_csrf_token(tok)}
    c.set_cookie('access_token_cookie', tok)
    return c, headers


anna, ah = client('user', ANNA)
max_, mh = client('owner', MAX_OWNER)
counter = [0]
findings = {}
calls = [0]


def note(case, field, kind, value, detail):
    key = (case, field, kind)
    count, first = findings.get(key, (0, None))
    findings[key] = (count + 1, first or f'{value!r:.60} -> {detail}'[:200])


def next_days(n=1):
    counter[0] += 1
    start = date.today() + timedelta(days=40 + (counter[0] * 3) % 1000)
    return start.isoformat(), (start + timedelta(days=n - 1)).isoformat()


reached = {}   # Weg -> Zahl der Aufrufe mit 2xx. Ein Weg ohne einen einzigen Treffer prueft NICHTS (Grundanfrage ungueltig) -> Fund "BLIND"


ONLY = os.environ.get('FIELD_PROBE_NUR')   # nur Wege, deren Name dieses Stueck enthaelt (schneller Lauf, waehrend man an einem Weg arbeitet; Aufbau laeuft immer)


def send(case, field, value, call, oracle, after=None):
    """after: raeumt nach JEDEM Aufruf auf (Zustand zuruecksetzen), damit auch der naechste Aufruf gueltig ankommt."""
    if ONLY and ONLY not in case:
        return
    calls[0] += 1
    reached.setdefault(case, 0)
    try:
        _send(case, field, value, call, oracle)
    finally:
        if after is not None:
            try:
                with app.app_context():
                    after()
                    db.session.commit()
            except Exception as exc:  # noqa: BLE001
                with app.app_context():
                    db.session.rollback()
                note(case, field, 'AUFRAEUMEN', value, f'{type(exc).__name__}: {str(exc)[:80]}')


def _send(case, field, value, call, oracle):
    try:
        response = call()
    except Exception as exc:  # noqa: BLE001
        with app.app_context():
            db.session.rollback()
        note(case, field, 'ABSTURZ', value, f'{type(exc).__name__}: {str(exc)[:80]}')
        return
    if response.status_code == 500:
        note(case, field, 'ABSTURZ', value, '500')
        return
    if 200 <= response.status_code < 300:
        reached[case] += 1
        try:
            with app.app_context():
                problems = oracle(response)
        except Exception as exc:  # noqa: BLE001
            with app.app_context():
                db.session.rollback()
            problems = [f'Orakel scheiterte: {type(exc).__name__}: {str(exc)[:60]}']
        for p in problems or []:
            note(case, field, 'UNSINN', value, p)


def sane_day(text, lo=2000, hi=2100):
    day = local_day(text)
    return day is not None and lo <= day.year <= hi


# ------------------------------------------------------------------ Direktanfrage
with app.app_context():
    EQ_ID = Equipment.query.filter_by(owner_id=MAX_OWNER, is_active=True, listing_type='equipment').first().id
    status = EquipmentStatus.query.filter_by(equipment_id=EQ_ID).order_by(EquipmentStatus.id.desc()).first()
    status.total_quantity, status.available_quantity = 5, 5
    db.session.commit()


def booking_body(**over):
    s, e = next_days(2)
    body = {'equipment_id': EQ_ID, 'user_id': ANNA, 'rental_start_date': s, 'rental_end_date': e, 'quantity': 1, 'delivery': False, 'delivery_address': ''}
    body.update(over)
    return body


def booking_oracle(response):
    data = response.json
    item = CartItem.query.get(data.get('cart_item_id'))
    out = []
    if not isinstance(item.quantity, int) or item.quantity < 1 or item.quantity > 5:
        out.append(f'Menge gespeichert: {item.quantity!r}')
    s, e = local_day(data.get('rental_start_date')), local_day(data.get('rental_end_date'))
    if s is None or e is None or e < s:
        out.append(f'Zeitraum gespeichert: {data.get("rental_start_date")!r} bis {data.get("rental_end_date")!r}')
    elif not sane_day(data.get('rental_start_date'), date.today().year, date.today().year + 3) or (e - s).days > 365:
        out.append(f'Zeitraum unplausibel: {s} bis {e}')
    if not isinstance(data.get('delivery'), bool):
        out.append(f'Lieferung gespeichert als {data.get("delivery")!r}')
    if len(str(data.get('delivery_address') or '')) > 300:
        out.append('Lieferadresse > 300 Zeichen')
    return out


for field in ('quantity', 'rental_start_date', 'rental_end_date', 'delivery', 'delivery_address', 'equipment_id', 'user_id'):
    for value in NASTY:
        body = booking_body(**{field: value})
        send('Direktanfrage', field, value, lambda body=body: anna.post('/direct/booking', json=body, headers=ah), booking_oracle)

# ------------------------------------------------------------------ Warenkorb-Position
cart = anna.post('/carts', json={'cart_name': 'Feldprobe', 'cart_status': 'active', 'user_id': ANNA}, headers=ah).json


def cart_oracle(response):
    data = response.json
    item = CartItem.query.get(data.get('id') or (data.get('cart_item') or {}).get('id'))
    if item is None:
        return []
    out = []
    if not isinstance(item.quantity, int) or not 1 <= item.quantity <= 5:
        out.append(f'Menge gespeichert: {item.quantity!r}')
    if not isinstance(item.rental_length, int) or not 1 <= item.rental_length <= 365:
        out.append(f'Dauer gespeichert: {item.rental_length!r}')
    if item.rental_rate not in ('hourly', 'daily', 'weekly', 'promo'):
        out.append(f'Preisart gespeichert: {item.rental_rate!r}')
    if (item.price_cents_at_addition or 0) < 0:
        out.append(f'Preis negativ: {item.price_cents_at_addition}')
    return out


for field in ('quantity', 'rental_length', 'rental_rate', 'equipment_id'):
    for value in NASTY:
        body = {'equipment_id': EQ_ID, 'quantity': 1, 'rental_rate': 'daily', 'rental_length': 1, field: value}
        send('Warenkorb-Position', field, value, lambda body=body: anna.post(f"/cart/{cart['id']}", json=body, headers=ah), cart_oracle)

# ------------------------------------------------------------------ Anzeige anlegen
BASE = {'name': 'Feldprobe-Kamera', 'type': 'Kamera', 'state': 'Nordrhein-Westfalen', 'city': 'Köln', 'postal_code': '50667', 'owner_id': MAX_OWNER,
        'totalQuantity': 2, 'availableQuantity': 2, 'availability_type': 'with_owner', 'purchase_price': 1000, 'purchase_year': 2022, 'condition_grade': 'B'}


def equipment_oracle(response):
    eq_id = (response.json.get('equipment') or response.json).get('id')
    eq = Equipment.query.get(eq_id)
    st = EquipmentStatus.query.filter_by(equipment_id=eq_id).order_by(EquipmentStatus.id.desc()).first()
    out = []
    if not eq.name or len(eq.name) > 120:
        out.append(f'Name: {eq.name!r:.50}')
    if st is None or not isinstance(st.total_quantity, int) or not 1 <= st.total_quantity <= 100000 or not 0 <= (st.available_quantity or 0) <= st.total_quantity:
        out.append(f'Bestand: gesamt {st and st.total_quantity!r}, frei {st and st.available_quantity!r}')
    if eq.postal_code and not (len(eq.postal_code) == 5 and eq.postal_code.isdigit()):
        out.append(f'PLZ: {eq.postal_code!r}')
    if eq.purchase_price is not None and (not isinstance(eq.purchase_price, (int, float)) or eq.purchase_price < 0 or eq.purchase_price > 10 ** 7):
        out.append(f'Kaufpreis: {eq.purchase_price!r}')
    if eq.purchase_year is not None and not 1900 <= eq.purchase_year <= date.today().year + 1:
        out.append(f'Kaufjahr: {eq.purchase_year!r}')
    if eq.condition_grade not in ('A+', 'A', 'B', 'C', 'D', None):
        out.append(f'Zustand: {eq.condition_grade!r}')
    if eq.availability_type not in ('freely_rentable', 'with_owner', None):
        out.append(f'Verleih-Typ: {eq.availability_type!r}')
    if eq.who_may_request not in ('all', 'verified', 'known'):   # "Wer darf anfragen" (7.11.2026, core/request_gate.py)
        out.append(f'Wer darf anfragen: {eq.who_may_request!r}')
    if eq.serial_number is not None and (not isinstance(eq.serial_number, str) or len(eq.serial_number) > 120):   # Seriennummer (Paket 3, 7.11.2026)
        out.append(f'Seriennummer: {type(eq.serial_number).__name__}, {len(str(eq.serial_number))} Zeichen')
    if eq.listing_type not in ('equipment', 'studio', 'location'):
        out.append(f'Art der Anzeige: {eq.listing_type!r}')
    if eq.owner_id != MAX_OWNER:
        out.append(f'Anbieter:in der neuen Anzeige: {eq.owner_id!r}')
    for key, limit in (('type', 60), ('sub_type', 80), ('make', 80), ('model', 80), ('description', 5000), ('state', 60), ('city', 80), ('address', 120),
                       ('country', 60)):
        v = getattr(eq, key, None)
        if v is not None and (not isinstance(v, str) or len(v) > limit):
            out.append(f'{key}: {type(v).__name__}, {len(str(v))} Zeichen (Grenze {limit})')
    return out


n = 0
for field in ('name', 'totalQuantity', 'availableQuantity', 'postal_code', 'purchase_price', 'purchase_year', 'condition_grade', 'type', 'city'):
    for value in NASTY:
        n += 1
        body = {**BASE, 'name': f'Feldprobe-Kamera {n}', field: value}
        send('Anzeige anlegen', field, value, lambda body=body: max_.post('/equipment', json=body, headers=mh), equipment_oracle)

# ------------------------------------------------------------------ Drehtag anlegen
project = anna.post('/projects', json={'title': 'Feldprobe-Projekt', 'user_id': ANNA}, headers=ah).json
PID = project.get('id') or project.get('project', {}).get('id')


def day_oracle(response):
    data = response.json
    row = ProjectDate.query.get(data.get('id') or (data.get('date') or {}).get('id')) if isinstance(data, dict) else None
    if row is None:
        return []
    out = []
    if not row.date or not 2000 <= row.date.year <= 2100:
        out.append(f'Datum: {row.date}')
    for key in ('start_time', 'end_time', 'call_time'):
        v = getattr(row, key)
        if v is not None and not (isinstance(v, str) and len(v) == 5 and v[2] == ':' and v[:2].isdigit() and v[3:].isdigit() and int(v[:2]) < 24 and int(v[3:]) < 60):
            out.append(f'{key}: {v!r}')
    for key in ('label', 'meeting_point'):
        if len(getattr(row, key) or '') > 200:
            out.append(f'{key} > 200 Zeichen')
    return out


for field in ('date', 'label', 'start_time', 'end_time', 'call_time', 'meeting_point', 'day_notes'):
    for value in NASTY:
        body = {'date': (date.today() + timedelta(days=30)).isoformat(), 'label': 'Probe', 'start_time': '08:00', 'end_time': '18:00', field: value}
        send('Drehtag anlegen', field, value, lambda body=body: anna.post(f'/project/{PID}/dates', json=body, headers=ah), day_oracle)

# ------------------------------------------------------------------ Projekt-Ausgabe
def expense_oracle(response):
    row = ProjectExpense.query.filter_by(project_id=PID).order_by(ProjectExpense.id.desc()).first()
    if row is None:
        return []
    out = []
    if not isinstance(row.amount_cents, int) or not 1 <= row.amount_cents <= 10 ** 6:
        out.append(f'Betrag: {row.amount_cents!r}')
    if not row.title or len(row.title) > 120:
        out.append(f'Titel: {row.title!r:.40}')
    return out


for field in ('amount_cents', 'title', 'kind', 'paid_by', 'split_among'):
    for value in NASTY:
        body = {'kind': 'expense', 'amount_cents': 500, 'title': 'Probe', 'paid_by': f'user:{ANNA}', 'split_among': [f'user:{ANNA}'], field: value}
        send('Projekt-Ausgabe', field, value, lambda body=body: anna.post(f'/project/{PID}/expenses', json=body, headers=ah), expense_oracle)

# ------------------------------------------------------------------ Rabatt der Verleiherin
s, e = next_days(2)
booked = anna.post('/direct/booking', json={'equipment_id': EQ_ID, 'user_id': ANNA, 'rental_start_date': s, 'rental_end_date': e, 'quantity': 1}, headers=ah).json
AG = booked.get('id')


def discount_oracle(response):
    ag = RentalAgreement.query.get(AG)
    out = []
    if ag.discount_cents is not None and (not isinstance(ag.discount_cents, int) or ag.discount_cents < 0 or ag.discount_cents > 10 ** 7):
        out.append(f'Rabatt-Betrag: {ag.discount_cents!r}')
    if ag.discount_percent is not None and not 0 <= ag.discount_percent <= 100:
        out.append(f'Rabatt-Prozent: {ag.discount_percent!r}')
    if len(ag.discount_label or '') > 60:
        out.append('Rabatt-Text > 60 Zeichen')
    return out


for field in ('percent', 'amount_cents', 'label'):
    for value in NASTY:
        body = {'percent': 10, 'label': 'Probe', field: value}
        if field == 'amount_cents':
            body = {'amount_cents': value, 'label': 'Probe'}
        send('Rabatt', field, value, lambda body=body: max_.post(f'/rental/agreements/{AG}/discount', json=body, headers=mh), discount_oracle)

# ------------------------------------------------------------------ Profil (PATCH)
from models import EquipmentBlockedDate, User  # noqa: E402


def profile_oracle(response):
    u = User.query.get(ANNA)
    out = []
    if not u.firstName or not u.firstName.strip() or not u.lastName or not u.lastName.strip():
        out.append(f'Name leer: {u.firstName!r} {u.lastName!r}')
    if u.active_radius is not None and not (isinstance(u.active_radius, int) and 0 <= u.active_radius <= 1000):
        out.append(f'Umkreis: {u.active_radius!r}')
    for key, limit in (('city', 80), ('profession', 100), ('bio', 2000), ('phone', 40), ('postal_code', 10), ('address', 150)):
        v = getattr(u, key)
        if v is not None and (not isinstance(v, str) or len(v) > limit):
            out.append(f'{key}: {type(v).__name__} Laenge {len(v) if isinstance(v, str) else "?"} (Grenze {limit})')
    for key in ('phone_visibility', 'email_visibility', 'address_visibility', 'mobility_visibility'):
        if getattr(u, key) not in ('private', 'collaborators', 'members', 'public', None):
            out.append(f'{key}: {getattr(u, key)!r}')
    if u.available_days is not None and not set(u.available_days.split(',')) <= {'mo', 'di', 'mi', 'do', 'fr', 'sa', 'so'}:
        out.append(f'available_days: {u.available_days!r}')
    for key in ('has_car', 'has_drivers_license', 'location_public', 'awards_opt_out', 'guest_preview_opt_in'):
        if not isinstance(getattr(u, key), (bool, type(None))):
            out.append(f'{key}: {getattr(u, key)!r}')
    return out


for field in ('firstName', 'lastName', 'city', 'profession', 'bio', 'phone', 'postal_code', 'active_radius', 'available_days', 'available_from', 'available_note',
              'phone_visibility', 'has_car', 'guest_preview_opt_in', 'website'):
    for value in NASTY:
        send('Profil aendern', field, value, lambda body={field: value}: anna.patch(f'/user/{ANNA}', json=body, headers=ah), profile_oracle)

# ------------------------------------------------------------------ Sperrtage der Anzeige
def blocked_oracle(response):
    rows = EquipmentBlockedDate.query.filter_by(equipment_id=EQ_ID).all()
    out = []
    if len(rows) > 370:
        out.append(f'{len(rows)} Sperrtage auf einmal')
    bad = [r.date for r in rows if r.date is None or not 2000 <= r.date.year <= 2100]
    if bad:
        out.append(f'Sperrtag ausserhalb 2000-2100: {bad[0]}')
    return out


for field in ('start_date', 'end_date', 'reason'):
    for value in NASTY:
        body = {'start_date': (date.today() + timedelta(days=5)).isoformat(), 'end_date': (date.today() + timedelta(days=7)).isoformat(), 'reason': 'Probe', field: value}
        send('Sperrtage', field, value, lambda body=body: max_.post(f'/equipment/{EQ_ID}/blocked-dates', json=body, headers=mh), blocked_oracle)

# ------------------------------------------------------------------ Projekt aendern (PATCH)
def project_oracle(response):
    pr = Project.query.get(PID)
    out = []
    if not pr.title or not pr.title.strip() or len(pr.title) > 200:
        out.append(f'Titel: {pr.title!r:.40}')
    if pr.status not in ('planning', 'active', 'completed', 'cancelled'):
        out.append(f'Status: {pr.status!r}')
    for key, limit in (('tagline', 200), ('genre', 80), ('description', 20000)):
        v = getattr(pr, key)
        if v is not None and (not isinstance(v, str) or len(v) > limit):
            out.append(f'{key}: Laenge {len(v) if isinstance(v, str) else "?"} (Grenze {limit})')
    return out


for field in ('title', 'status', 'privacy', 'genre', 'tagline', 'description', 'is_published', 'tags', 'accent_color', 'creator_role', 'result_description',
              'result_video_url', 'cover_image'):
    for value in NASTY:
        send('Projekt aendern', field, value, lambda body={field: value}: anna.patch(f'/project/{PID}', json=body, headers=ah), project_oracle)

# ------------------------------------------------------------------ Zustandsbericht und Einwand
from models import ConditionReport  # noqa: E402

with app.app_context():
    ag_row = db.session.get(RentalAgreement, AG)
    ag_row.agreement_status, ag_row.owner_decision, ag_row.user_decision = 'active', 'accept', 'accept'
    db.session.commit()


def report_oracle(response):
    row = ConditionReport.query.filter_by(agreement_id=AG).order_by(ConditionReport.id.desc()).first()
    out = []
    if row.phase not in ('pickup', 'return'):
        out.append(f'Phase: {row.phase!r}')
    if row.checklist is not None and not (isinstance(row.checklist, list) and len(row.checklist) <= 30 and all(
            isinstance(i, dict) and isinstance(i.get('label'), str) and isinstance(i.get('checked'), bool) for i in row.checklist)):
        out.append(f'Checkliste: {str(row.checklist)[:50]}')
    if row.notes is not None and (not isinstance(row.notes, str) or len(row.notes) > 2000):
        out.append(f'Notiz: {type(row.notes).__name__} {len(str(row.notes))} Zeichen')
    return out


for field in ('phase', 'checklist', 'notes', 'photos'):
    for value in NASTY:
        body = {'agreement_id': AG, 'phase': 'pickup', 'checklist': [{'label': 'Punkt', 'checked': True}], 'notes': 'ok', 'photos': [], field: value}
        send('Zustandsbericht', field, value, lambda body=body: anna.post('/condition-reports', json=body, headers=ah), report_oracle)

with app.app_context():
    rep = ConditionReport(agreement_id=AG, phase='return', created_by='owner', checklist=[], notes='x', status='pending')
    db.session.add(rep)
    db.session.commit()
    REP = rep.id


def dispute_oracle(response):
    row = ConditionReport.query.get(REP)
    out = []
    if row.status == 'disputed' and (not isinstance(row.dispute_notes, str) or not row.dispute_notes.strip() or len(row.dispute_notes) > 1000):
        out.append(f'Einwand ohne/mit unsinnigem Text: {str(row.dispute_notes)[:40]!r}')
    return out


for field in ('action', 'dispute_notes'):
    for value in NASTY:
        body = {'action': 'dispute', 'dispute_notes': 'Der Kratzer war schon da', field: value}
        send('Einwand', field, value, lambda body=body: anna.patch(f'/condition-reports/{REP}', json=body, headers=ah), dispute_oracle)
        with app.app_context():
            row = db.session.get(ConditionReport, REP)
            row.status, row.dispute_notes = 'pending', None
            db.session.commit()

# ================================================================== (6.11.2026) Nachrichten, Bewertungen, Projekt-Team, Aenderungen
import json  # noqa: E402
from core.collaborators import person_keys  # noqa: E402
from core.project_fields import DEPARTMENTS  # noqa: E402
from core.system_accounts import real_people_filter, system_kind_by_id  # noqa: E402
from core.thread_access import _norm as norm_key  # noqa: E402
from models import (Block, EquipmentOwner, LocationReview, Message, ProjectChannel, ProjectChannelMember, ProjectChatMessage,  # noqa: E402
                    ProjectCrew, ProjectMember, RentalChange, Review, Thread, ThreadParticipant)

LONG_TEXT = ['q' * 5001, 'q' * 60000]


def fuzz(case, fields, base, make_call, oracle, after=None, extra=None):
    """Je Feld und je Wert ein Aufruf mit base + {feld: wert}. base darf eine Funktion sein (frische Daten je Aufruf).
    make_call(body) -> Funktion ohne Argumente. extra: {feld: [zusaetzliche Werte]} -- gueltige Randwerte, die NASTY nicht enthaelt."""
    for field in fields:
        for value in NASTY + list((extra or {}).get(field, ())):
            body = {**(base() if callable(base) else base)}
            if '.' in field:   # verschachtelt: "person.id" setzt body["person"]["id"]
                parent, child = field.split('.', 1)
                body[parent] = {**body[parent], child: value}
            else:
                body[field] = value
            send(case, field, value, make_call(body), oracle, after)


with app.app_context():
    ANNA_KEYS = {norm_key(k) for k in person_keys('user', ANNA)}
    anna_owner_ids = [i for k, i in person_keys('user', ANNA) if k == 'owner']
    PARTNER, INVITEE = [u.id for u in User.query.filter(User.id.notin_([1, ANNA]), User.email_verified_at.isnot(None),
                                                         User.anonymized_at.is_(None)).order_by(User.id).limit(2)]
    GONE = [u.id for u in User.query.filter(User.anonymized_at.isnot(None))]
    UNCONFIRMED = [u.id for u in User.query.filter(User.email_verified_at.is_(None), User.anonymized_at.is_(None))]
    OTHER_OWNER = EquipmentOwner.query.filter(EquipmentOwner.id.notin_([MAX_OWNER] + anna_owner_ids), EquipmentOwner.anonymized_at.is_(None),
                                              EquipmentOwner.email_verified_at.isnot(None), real_people_filter()).order_by(EquipmentOwner.id).first().id
    BLOCKS_BEFORE = {b.id for b in Block.query.all()}
    MINE_THREADS = {tp.thread_id for tp in ThreadParticipant.query.all() if norm_key((tp.participant_type, tp.participant_id)) in ANNA_KEYS}
    FOREIGN_THREAD = next((t.id for t in Thread.query.order_by(Thread.id) if t.id not in MINE_THREADS), None)


def person_row(kind, pid):
    return (EquipmentOwner if kind == 'owner' else User).query.get(pid)


def unreachable(kind, pid):
    """Grund, warum diese Person fuer andere gar nicht erreichbar sein sollte (geloescht, E-Mail nie bestaetigt) -- sonst None.
    Je PERSON (Nutzer- und Anbieter-Zeile zusammen); Admins und System-Konten sind ausgenommen."""
    first = person_row(kind, pid)
    if first is None:
        return 'Person gibt es nicht'
    if kind == 'owner' and system_kind_by_id(pid):
        return None
    rows = [r for r in (person_row(k, i) for k, i in person_keys(kind, pid)) if r is not None] or [first]
    if any(getattr(r, 'is_admin', False) for r in rows):
        return None
    if all(r.anonymized_at is not None for r in rows):
        return 'geloeschtes Konto'
    if not any(r.email_verified_at is not None for r in rows):
        return 'Konto ohne bestaetigte E-Mail'
    return None


# ------------------------------------------------------------------ Nachricht senden / im Gespraech antworten
def link_problem(raw):
    if raw is None:
        return None
    try:
        links = json.loads(raw)
    except ValueError:
        return 'links ist kein JSON'
    ok = isinstance(links, list) and all(isinstance(item, dict) and item.get('kind') in ('equipment', 'project', 'agreement')
                                         and isinstance(item.get('id'), int) and isinstance(item.get('label'), str) for item in links)
    return None if ok else f'links unsinnig: {raw[:50]}'


def message_problems(msg, tid):
    """Pruefung einer gespeicherten privaten Nachricht: Inhalt, Absender (ich), Link-Karten, genau zwei Teilnehmer, Gegenueber erreichbar."""
    out = []
    text = msg.content
    if not isinstance(text, str) or not text.strip() or text != text.strip() or len(text) > 5000:
        out.append(f'Inhalt: {type(text).__name__}, {len(text) if isinstance(text, str) else "?"} Zeichen')
    if norm_key((msg.user_type, msg.sender_id)) not in ANNA_KEYS:
        out.append(f'Absender ist nicht ich: {msg.user_type}:{msg.sender_id}')
    why = link_problem(msg.links)
    if why:
        out.append(why)
    parts = ThreadParticipant.query.filter_by(thread_id=tid).all()
    if len(parts) != 2 or len({norm_key((p.participant_type, p.participant_id)) for p in parts}) != 2:
        out.append(f'{len(parts)} Teilnehmer im Gespraech')
    for p in parts:
        if norm_key((p.participant_type, p.participant_id)) not in ANNA_KEYS:
            reason = unreachable('owner' if p.participant_type == 'owner' else 'user', p.participant_id)
            if reason:
                out.append(f'Nachricht an: {reason}')
    return out


def message_oracle(response):
    tid = response.json.get('thread_id') if isinstance(response.json, dict) else None
    msg = Message.query.filter_by(thread_id=tid).order_by(Message.id.desc()).first() if isinstance(tid, int) else None
    return message_problems(msg, tid) if msg is not None else [f'Antwort ohne Nachricht (thread_id {tid!r})']


def accept_requests():
    for t in Thread.query.filter(Thread.request_status.in_(('pending', 'declined'))):
        t.request_status = 'accepted'   # sonst blockt die Grenze fuer unbeantwortete Anfragen jeden weiteren Aufruf


MSG_BASES = {'Nachricht an Anbieter:in': {'recipient_id': MAX_OWNER, 'recipient_type': 'owner', 'content': 'Hallo, ist die Kamera frei?',
                                          'source': 'equipment', 'equipment_id': EQ_ID},
             'Nachricht an Nutzer:in': {'recipient_id': PARTNER, 'recipient_type': 'user', 'content': 'Hast du Lust auf ein Projekt?', 'source': 'profile'}}
for case_name, base_body in MSG_BASES.items():
    fuzz(case_name, ('recipient_id', 'recipient_type', 'content', 'source', 'equipment_id', 'thread_id', 'subject'), base_body,
         lambda body: (lambda: anna.post('/thread/start', json=body, headers=ah)), message_oracle, accept_requests,
         extra={'recipient_id': GONE + UNCONFIRMED, 'recipient_type': ['admin', 'Owner'], 'content': LONG_TEXT,
                'source': ['equipment', 'profile', 'admin'], 'thread_id': [FOREIGN_THREAD] if FOREIGN_THREAD else []})

# ------------------------------------------------------------------ Mehrfachauswahl (ausblenden / gelesen) -- darf NUR meine Gespraeche anfassen
with app.app_context():
    T_MINE = max(tp.thread_id for tp in ThreadParticipant.query.all() if norm_key((tp.participant_type, tp.participant_id)) in ANNA_KEYS)


def foreign_state():
    return {tp.id: (tp.hidden_at, tp.last_read_at) for tp in ThreadParticipant.query.all()
            if norm_key((tp.participant_type, tp.participant_id)) not in ANNA_KEYS}


with app.app_context():
    FOREIGN_BEFORE = foreign_state()


def bulk_oracle(response):
    now = foreign_state()
    changed = [k for k in now if now[k] != FOREIGN_BEFORE.get(k)]
    out = [f'Gespraeche anderer Personen veraendert ({len(changed)} Zeilen)'] if changed else []
    updated = response.json.get('updated') if isinstance(response.json, dict) else None
    if not isinstance(updated, int) or not 0 <= updated <= 200:
        out.append(f'Zahl der geaenderten Gespraeche: {updated!r}')
    return out


def unhide_mine():
    for tp in ThreadParticipant.query.all():
        if norm_key((tp.participant_type, tp.participant_id)) in ANNA_KEYS:
            tp.hidden_at = None


fuzz('Mehrfachauswahl', ('thread_ids', 'action'), {'thread_ids': [T_MINE], 'action': 'read'},
     lambda body: (lambda: anna.post('/threads/bulk', json=body, headers=ah)), bulk_oracle, unhide_mine,
     extra={'thread_ids': [[T_MINE, FOREIGN_THREAD or 1], [FOREIGN_THREAD or 1], list(range(1, 201)), list(range(1, 202)), [str(T_MINE)]],
            'action': ['hide', 'read', 'unread', 'HIDE']})

# ------------------------------------------------------------------ Nachrichtenanfrage beantworten
with app.app_context():
    req = Thread(subject=None, source='profile', request_status='pending', request_from_type='owner', request_from_id=OTHER_OWNER)
    db.session.add(req)
    db.session.flush()
    db.session.add_all([ThreadParticipant(thread_id=req.id, participant_type='owner', participant_id=OTHER_OWNER),
                        ThreadParticipant(thread_id=req.id, participant_type='user', participant_id=ANNA)])
    db.session.add(Message(thread_id=req.id, sender_id=OTHER_OWNER, recipient_id=ANNA, user_type='owner', content='Hallo Anna', message_status='Delivered'))
    db.session.commit()
    T_REQ = req.id


def request_oracle(response):
    status = Thread.query.get(T_REQ).request_status
    return [] if status in ('pending', 'accepted', 'declined') else [f'Anfrage-Status: {status!r}']


def reopen_request():
    Thread.query.get(T_REQ).request_status = 'pending'
    for tp in ThreadParticipant.query.filter_by(thread_id=T_REQ):
        tp.hidden_at = None
    for b in Block.query.filter(Block.id.notin_(BLOCKS_BEFORE)):
        db.session.delete(b)


fuzz('Anfrage beantworten', ('action',), {'action': 'accept'}, lambda body: (lambda: anna.post(f'/thread/{T_REQ}/request', json=body, headers=ah)),
     request_oracle, reopen_request, extra={'action': ['accept', 'decline', 'block', 'ACCEPT']})


# ------------------------------------------------------------------ Person blockieren
def block_oracle(response):
    out = []
    for b in Block.query.filter(Block.id.notin_(BLOCKS_BEFORE)):
        target = person_row(b.blocked_type, b.blocked_id) if b.blocked_type in ('user', 'owner') else None
        if norm_key((b.blocker_type, b.blocker_id)) not in ANNA_KEYS:
            out.append(f'Sperre stammt nicht von mir: {b.blocker_type}:{b.blocker_id}')
        if target is None:
            out.append(f'Gesperrte Person gibt es nicht: {b.blocked_type}:{b.blocked_id}')
        elif norm_key((b.blocked_type, b.blocked_id)) in ANNA_KEYS or getattr(target, 'is_admin', False):
            out.append('Sperre gegen mich selbst oder gegen die Moderation')
    return out


def drop_blocks():
    for b in Block.query.filter(Block.id.notin_(BLOCKS_BEFORE)):
        db.session.delete(b)


fuzz('Blockieren', ('target_type', 'target_id'), {'target_type': 'user', 'target_id': PARTNER}, lambda body: (lambda: anna.post('/blocks', json=body, headers=ah)),
     block_oracle, drop_blocks, extra={'target_id': GONE + UNCONFIRMED + [1, ANNA], 'target_type': ['owner', 'admin']})

# ------------------------------------------------------------------ Bewertung nach einer Ausleihe
POSITIVE = ('zuverlaessig', 'freundlich', 'puenktlich', 'professionell', 'gute_kommunikation')
NEGATIVE = ('unzuverlaessig', 'unfreundlich', 'unpuenktlich', 'unprofessionell', 'schlechte_kommunikation')


def review_problems(r):
    stars, comment = r.review_stars, r.review_comment
    if not isinstance(stars, int) or isinstance(stars, bool) or not 1 <= stars <= 5:
        return [f'Sterne: {stars!r}']
    out = []
    if not isinstance(comment, str) or len(comment) > 1000 or comment != ' '.join(comment.split()):
        out.append(f'Kommentar: {type(comment).__name__}, {len(comment) if isinstance(comment, str) else "?"} Zeichen')
    elif stars <= 2 and len(comment) < 10:
        out.append(f'Kritik ({stars} Sterne) ohne Begruendung: {comment!r}')
    allowed = POSITIVE if stars >= 4 else NEGATIVE if stars <= 2 else ()
    names = [a.attribute for a in r.attributes]
    if len(set(names)) != len(names) or any(n not in allowed for n in names) or any(a.is_positive != (stars >= 4) for a in r.attributes):
        out.append(f'Eigenschaften passen nicht zu {stars} Sternen: {names}')
    if r.reviewer_type not in ('user', 'owner'):
        out.append(f'Seite: {r.reviewer_type!r}')
    return out


REVIEW_EXTRA = {'review_stars': [1, 2, 3, 4, 5, 6, 3.0], 'review_comment': LONG_TEXT + ['  viele   Leerzeichen  ', 'kurz', 'a' * 1001],
                'attributes': [['zuverlaessig'], ['zuverlaessig', 'zuverlaessig'], ['unzuverlaessig'], [1, None, ['x']], 'zuverlaessig', ['x' * 5000]]}
s2, e2 = next_days(2)
AG2 = anna.post('/direct/booking', json={'equipment_id': EQ_ID, 'user_id': ANNA, 'rental_start_date': s2, 'rental_end_date': e2, 'quantity': 1}, headers=ah).json.get('id')
with app.app_context():
    done = db.session.get(RentalAgreement, AG2)
    done.agreement_status, done.completed_at = 'completed', datetime.utcnow()
    db.session.commit()


def review_post_oracle(response):
    rows = Review.query.filter_by(agreement_id=AG2).all()
    out = [f'{len(rows)} Bewertungen derselben Seite zu einer Ausleihe'] if len(rows) != 1 else []
    for r in rows:
        out += review_problems(r)
        if (r.user_id, r.owner_id) != (ANNA, MAX_OWNER):
            out.append(f'Bewertete Personen: Nutzer:in {r.user_id}, Anbieter:in {r.owner_id}')
    return out


def drop_reviews():
    for r in Review.query.filter_by(agreement_id=AG2):
        db.session.delete(r)


REVIEW_BASE = {'agreement_id': AG2, 'review_stars': 5, 'review_comment': 'Alles bestens, gerne wieder', 'attributes': ['zuverlaessig']}
fuzz('Bewertung abgeben', ('agreement_id', 'review_stars', 'review_comment', 'attributes'), REVIEW_BASE,
     lambda body: (lambda: anna.post('/review', json=body, headers=ah)), review_post_oracle, drop_reviews, extra=REVIEW_EXTRA)

RID_A = anna.post('/review', json=REVIEW_BASE, headers=ah).json['id']
RID_M = max_.post('/review', json={**REVIEW_BASE, 'review_comment': 'Pünktlich zurückgebracht'}, headers=mh).json['id']
EDIT_BASE = {'review_stars': 4, 'review_comment': 'Weiterhin gut', 'attributes': ['freundlich']}
fuzz('Bewertung aendern (Nutzer:in)', ('review_stars', 'review_comment', 'attributes'), EDIT_BASE,
     lambda body: (lambda: anna.patch(f'/user/{ANNA}/review/{RID_A}/', json=body, headers=ah)), lambda response: review_problems(Review.query.get(RID_A)),
     extra=REVIEW_EXTRA)
fuzz('Bewertung aendern (Anbieter:in)', ('review_stars', 'review_comment', 'attributes'), EDIT_BASE,
     lambda body: (lambda: max_.patch(f'/owner/{MAX_OWNER}/review/{RID_M}/', json=body, headers=mh)), lambda response: review_problems(Review.query.get(RID_M)),
     extra=REVIEW_EXTRA)

# ------------------------------------------------------------------ Erfahrung mit einem Drehort
with app.app_context():
    LOC = Equipment.query.filter_by(listing_type='location', is_active=True, is_community_owned=True).order_by(Equipment.id).first().id


def location_oracle(response):
    rows = LocationReview.query.filter_by(equipment_id=LOC, reviewer_id=ANNA, reviewer_type='user').all()
    out = [f'{len(rows)} Berichte im Monat'] if len(rows) != 1 else []
    for r in rows:
        for key in ('still_exists', 'shooting_allowed'):
            if getattr(r, key) not in (True, False, None):
                out.append(f'{key}: {getattr(r, key)!r}')
        for key in ('access_quality', 'atmosphere'):
            v = getattr(r, key)
            if v is not None and (not isinstance(v, int) or isinstance(v, bool) or not 1 <= v <= 5):
                out.append(f'{key}: {v!r}')
        if r.notes is not None and (not isinstance(r.notes, str) or not r.notes.strip() or len(r.notes) > 1000):
            out.append(f'Notiz: {type(r.notes).__name__}, {len(str(r.notes))} Zeichen')
        if r.visited_at is not None and not date(1990, 1, 1) <= r.visited_at <= date.today():
            out.append(f'Besuchsdatum: {r.visited_at}')
        if all(getattr(r, key) is None for key in ('still_exists', 'shooting_allowed', 'access_quality', 'atmosphere', 'notes')):
            out.append('Bericht ohne eine einzige Antwort')
    return out


def drop_location_reviews():
    for r in LocationReview.query.filter_by(equipment_id=LOC, reviewer_id=ANNA, reviewer_type='user'):
        db.session.delete(r)


today_text, tomorrow_text = date.today().isoformat(), (date.today() + timedelta(days=1)).isoformat()
fuzz('Drehort-Erfahrung', ('visited_at', 'still_exists', 'shooting_allowed', 'access_quality', 'atmosphere', 'notes'),
     {'still_exists': True, 'shooting_allowed': True, 'access_quality': 4, 'atmosphere': 5, 'notes': 'Netter Ort',
      'visited_at': (date.today() - timedelta(days=10)).isoformat()},
     lambda body: (lambda: anna.post(f'/location/{LOC}/reviews', json=body, headers=ah)), location_oracle, drop_location_reviews,
     extra={'visited_at': [today_text, tomorrow_text, '1989-12-31', '1990-01-01', '06.11.2026'], 'notes': LONG_TEXT,
            'access_quality': [1, 5, 6], 'atmosphere': [0, 5, 6]})

# ------------------------------------------------------------------ Projekt-Team: Kanaele, Chat, Einladungen, Rechte, Crew-Bedarf
anna.get(f'/project/{PID}/channels', headers=ah)   # legt den Kanal "Alle" an
with app.app_context():
    GENERAL = ProjectChannel.query.filter_by(project_id=PID, is_general=True).first().id
    db.session.add(ProjectMember(project_id=PID, user_id=PARTNER, permission_level='collaborator', status='active', role_display='Kamera', department='kamera'))
    sub = ProjectChannel(project_id=PID, name='Kamera-Team', department='kamera')
    db.session.add(sub)
    db.session.commit()
    SUB = sub.id
    TEAM_ID = ProjectMember.query.filter_by(project_id=PID, user_id=PARTNER).first().id
    KEEP_CHANNELS = {c.id for c in ProjectChannel.query.filter_by(project_id=PID)}
    KEEP_MEMBERS = {m.id for m in ProjectMember.query.filter_by(project_id=PID)}


def channel_problems(c):
    out = []
    if not isinstance(c.name, str) or not c.name.strip() or len(c.name) > 40 or c.name != c.name.strip() or c.name.startswith('#'):
        out.append(f'Kanalname: {c.name!r:.50}')
    if c.department is not None and c.department not in DEPARTMENTS:
        out.append(f'Bereich: {c.department!r}')
    if not isinstance(c.is_closed, bool):
        out.append(f'geschlossen: {c.is_closed!r}')
    return out


def new_channels():
    return ProjectChannel.query.filter(ProjectChannel.project_id == PID, ProjectChannel.id.notin_(KEEP_CHANNELS))


def drop_new_channels():
    for c in new_channels():
        db.session.delete(c)


fuzz('Kanal anlegen', ('name', 'department'), {'name': 'Licht-Team', 'department': 'licht'},
     lambda body: (lambda: anna.post(f'/project/{PID}/channels', json=body, headers=ah)),
     lambda response: [p for c in new_channels() for p in channel_problems(c)], drop_new_channels,
     extra={'name': ['#Licht', '  #  ', 'a' * 40, 'a' * 41, '##x'], 'department': list(DEPARTMENTS)})


def reset_sub_channel():
    c = ProjectChannel.query.get(SUB)
    c.name, c.is_closed = 'Kamera-Team', False


fuzz('Kanal aendern', ('name', 'is_closed'), {'name': 'Kamera-Team', 'is_closed': False},
     lambda body: (lambda: anna.patch(f'/project/{PID}/channel/{SUB}', json=body, headers=ah)),
     lambda response: channel_problems(ProjectChannel.query.get(SUB)), reset_sub_channel, extra={'name': ['#Kamera', 'a' * 41]})


def channel_member_oracle(response):
    out = []
    for m in ProjectChannelMember.query.filter_by(channel_id=SUB).all():
        if bool(m.user_id) == bool(m.owner_id):
            out.append(f'Kanal-Mitglied: Nutzer:in {m.user_id}, Anbieter:in {m.owner_id}')
            continue
        kind, pid = ('user', m.user_id) if m.user_id else ('owner', m.owner_id)
        if person_row(kind, pid) is None:
            out.append(f'Kanal-Mitglied gibt es nicht: {kind}:{pid}')
        elif not any(pm.status in ('active', None) and ((kind == 'user' and pm.user_id == pid) or (kind == 'owner' and pm.owner_id == pid))
                     for pm in ProjectMember.query.filter_by(project_id=PID)) and ('user', ANNA) != (kind, pid):
            out.append(f'Kanal-Mitglied ist nicht im Team: {kind}:{pid}')
    return out


def drop_channel_members():
    for m in ProjectChannelMember.query.filter_by(channel_id=SUB):
        db.session.delete(m)


fuzz('Kanal-Mitglied', ('user_id', 'owner_id'), {'user_id': PARTNER}, lambda body: (lambda: anna.post(f'/project/{PID}/channel/{SUB}/members', json=body, headers=ah)),
     channel_member_oracle, drop_channel_members, extra={'user_id': [INVITEE, ANNA], 'owner_id': [OTHER_OWNER]})


def chat_oracle(response):
    out = []
    for m in ProjectChatMessage.query.filter_by(channel_id=GENERAL).all():
        t = m.content
        if m.deleted_at is None and (not isinstance(t, str) or not t.strip() or t != t.strip() or len(t) > 2000):
            out.append(f'Chat-Inhalt: {type(t).__name__}, {len(t) if isinstance(t, str) else "?"} Zeichen')
        if bool(m.user_id) == bool(m.owner_id):
            out.append(f'Chat-Absender: Nutzer:in {m.user_id}, Anbieter:in {m.owner_id}')
    return out


def drop_chat():
    for m in ProjectChatMessage.query.filter_by(channel_id=GENERAL):
        db.session.delete(m)


fuzz('Chat-Nachricht', ('content',), {'content': 'Treffen um 8 Uhr am Set'}, lambda body: (lambda: anna.post(f'/project/{PID}/channel/{GENERAL}/messages', json=body, headers=ah)),
     chat_oracle, drop_chat, extra={'content': ['x' * 2000, 'x' * 2001] + LONG_TEXT})


def member_problems(m):
    out = []
    if m.permission_level not in ('admin', 'editor', 'collaborator'):
        out.append(f'Rechte: {m.permission_level!r}')
    if m.department is not None and m.department not in DEPARTMENTS:
        out.append(f'Bereich: {m.department!r}')
    if m.role_display is not None and (not isinstance(m.role_display, str) or len(m.role_display) > 80):
        out.append(f'Funktion: {type(m.role_display).__name__}, {len(str(m.role_display))} Zeichen')
    if not isinstance(m.is_contact_person, bool):
        out.append(f'Ansprechperson: {m.is_contact_person!r}')
    if bool(m.user_id) == bool(m.owner_id):
        out.append(f'Person: Nutzer:in {m.user_id}, Anbieter:in {m.owner_id}')
    if m.status not in ('invited', 'active', 'declined', None):
        out.append(f'Status: {m.status!r}')
    return out


def new_members():
    return ProjectMember.query.filter(ProjectMember.project_id == PID, ProjectMember.id.notin_(KEEP_MEMBERS))


def invite_oracle(response):
    out = []
    for m in new_members():
        out += member_problems(m)
        if m.status != 'invited':
            out.append(f'Einladung hat Status {m.status!r}')
        reason = unreachable(*(('user', m.user_id) if m.user_id else ('owner', m.owner_id))) if (m.user_id or m.owner_id) else 'keine Person'
        if reason:
            out.append(f'Einladung an: {reason}')
    return out


def drop_new_members():
    for m in new_members():
        db.session.delete(m)


INVITE_FIELDS = {'role_display': 'Licht', 'permission_level': 'collaborator', 'department': 'licht', 'is_contact_person': False}
INVITE_EXTRA = {'permission_level': ['admin', 'editor', 'collaborator', 'Admin', 'owner'], 'department': list(DEPARTMENTS) + ['Kamera'],
                'role_display': ['x' * 80, 'x' * 81, '  Licht  ']}
fuzz('Team einladen (Nutzer:in)', ('user_id', 'owner_id', *INVITE_FIELDS), {'user_id': INVITEE, **INVITE_FIELDS},
     lambda body: (lambda: anna.post(f'/project/{PID}/members', json=body, headers=ah)), invite_oracle, drop_new_members,
     extra={**INVITE_EXTRA, 'user_id': GONE + UNCONFIRMED + [PARTNER, ANNA, 1], 'owner_id': [OTHER_OWNER]})
fuzz('Team einladen (Anbieter:in)', ('owner_id', 'user_id'), {'owner_id': OTHER_OWNER, **INVITE_FIELDS},
     lambda body: (lambda: anna.post(f'/project/{PID}/members', json=body, headers=ah)), invite_oracle, drop_new_members,
     extra={'owner_id': [MAX_OWNER], 'user_id': [INVITEE]})


def reset_team_member():
    m = ProjectMember.query.get(TEAM_ID)
    m.permission_level, m.role_display, m.department, m.is_contact_person = 'collaborator', 'Kamera', 'kamera', False
    drop_new_members()


fuzz('Team aendern (Rechte)', tuple(INVITE_FIELDS), {'role_display': 'Licht', 'permission_level': 'editor', 'department': 'licht', 'is_contact_person': False},
     lambda body: (lambda: anna.patch(f'/project/{PID}/members/{TEAM_ID}', json=body, headers=ah)), lambda response: member_problems(ProjectMember.query.get(TEAM_ID)),
     reset_team_member, extra=INVITE_EXTRA)


def crew_problems(c):
    out = []
    if not isinstance(c.role_name, str) or not c.role_name.strip() or len(c.role_name) > 80:
        out.append(f'Rolle: {c.role_name!r:.40}')
    if c.kind not in ('crew', 'cast'):
        out.append(f'Art: {c.kind!r}')
    if c.department is not None and c.department not in DEPARTMENTS:
        out.append(f'Bereich: {c.department!r}')
    for key, limit in (('description', 300), ('for_dates', 200)):
        v = getattr(c, key)
        if v is not None and (not isinstance(v, str) or len(v) > limit):
            out.append(f'{key}: {type(v).__name__}, {len(str(v))} Zeichen (Grenze {limit})')
    persons = bool(c.user_id) + bool(c.owner_id)
    if c.status not in ('needed', 'requested', 'confirmed', 'secured'):
        out.append(f'Status: {c.status!r}')
    elif c.status in ('requested', 'confirmed') and persons != 1:
        out.append(f'Status {c.status} ohne genau eine Person')
    elif c.status in ('needed', 'secured') and persons:
        out.append(f'Status {c.status} MIT Person')
    if persons == 1:
        reason = unreachable(*(('user', c.user_id) if c.user_id else ('owner', c.owner_id)))
        if reason:
            out.append(f'Crew-Rolle zugewiesen an: {reason}')
    return out


with app.app_context():
    first_crew = ProjectCrew(project_id=PID, role_name='Ton', kind='crew', department='ton', status='needed')
    db.session.add(first_crew)
    db.session.commit()
    CREW = first_crew.id
    KEEP_CREW = {c.id for c in ProjectCrew.query.filter_by(project_id=PID)}


def new_crew():
    return ProjectCrew.query.filter(ProjectCrew.project_id == PID, ProjectCrew.id.notin_(KEEP_CREW))


def drop_new_crew():
    for c in new_crew():
        db.session.delete(c)


CREW_FIELDS = {'role_name': 'Kamera-Assistenz', 'kind': 'crew', 'department': 'kamera', 'description': 'Erfahrung mit Funkstrecken', 'for_dates': 'all'}
CREW_EXTRA = {'kind': ['crew', 'cast', 'Cast'], 'department': list(DEPARTMENTS), 'description': ['x' * 300, 'x' * 301],
              'for_dates': ['x' * 200, 'x' * 201], 'role_name': ['x' * 80, 'x' * 81], 'status': ['needed', 'requested', 'confirmed', 'secured']}
fuzz('Crew-Bedarf anlegen', tuple(CREW_FIELDS) + ('status',), CREW_FIELDS, lambda body: (lambda: anna.post(f'/project/{PID}/crew', json=body, headers=ah)),
     lambda response: [p for c in new_crew() for p in crew_problems(c) + ([] if c.status == 'needed' else [f'neuer Bedarf hat Status {c.status!r}'])],
     drop_new_crew, extra=CREW_EXTRA)


def reset_crew():
    c = ProjectCrew.query.get(CREW)
    c.user_id = c.owner_id = None
    c.status, c.role_name, c.kind, c.department, c.description, c.for_dates = 'needed', 'Ton', 'crew', 'ton', None, None
    drop_new_members()


fuzz('Crew-Bedarf aendern', tuple(CREW_FIELDS) + ('status', 'user_id', 'owner_id'), CREW_FIELDS,
     lambda body: (lambda: anna.patch(f'/project/{PID}/crew/{CREW}', json=body, headers=ah)), lambda response: crew_problems(ProjectCrew.query.get(CREW)),
     reset_crew, extra={**CREW_EXTRA, 'user_id': [INVITEE, PARTNER] + GONE + UNCONFIRMED, 'owner_id': [OTHER_OWNER]})

# ------------------------------------------------------------------ Aenderung einer Ausleihe vorschlagen / beantworten, Nachricht zur Ausleihe
s3, e3 = next_days(2)
AG3 = anna.post('/direct/booking', json={'equipment_id': EQ_ID, 'user_id': ANNA, 'rental_start_date': s3, 'rental_end_date': e3, 'quantity': 1}, headers=ah).json.get('id')
with app.app_context():
    ag3 = db.session.get(RentalAgreement, AG3)
    ORIG3 = (ag3.rental_start_date, ag3.rental_end_date, ag3.cart_item.quantity, ag3.cart_item.rental_length)
    STATE3 = (ag3.user_decision, ag3.owner_decision, ag3.agreement_status)


def reset_agreement3():
    ag = db.session.get(RentalAgreement, AG3)
    ag.rental_start_date, ag.rental_end_date = ORIG3[0], ORIG3[1]
    ag.cart_item.quantity, ag.cart_item.rental_length = ORIG3[2], ORIG3[3]
    for c in RentalChange.query.filter_by(agreement_id=AG3):
        db.session.delete(c)


def set_agreement3(user_decision, owner_decision, status):
    with app.app_context():
        ag = db.session.get(RentalAgreement, AG3)
        ag.user_decision, ag.owner_decision, ag.agreement_status = user_decision, owner_decision, status
        db.session.commit()


def change_base():
    start, end = next_days(2)
    return {'start': start, 'end': end, 'quantity': 1, 'note': 'Passt besser in den Drehplan'}


def change_problems():
    """Pruefung des juengsten Aenderungsvorschlags UND der Ausleihe selbst (bei direkter Aenderung wurde sie schon geaendert)."""
    out = []
    ch = RentalChange.query.filter_by(agreement_id=AG3).order_by(RentalChange.id.desc()).first()
    ag = db.session.get(RentalAgreement, AG3)
    if ch is not None:
        s, e = local_day(ch.new_start), local_day(ch.new_end)
        if s is None or e is None or e < s or (e - s).days + 1 > 365 or not date.today().year - 1 <= s.year <= date.today().year + 4:
            out.append(f'Vorschlag: {ch.new_start!r} bis {ch.new_end!r}')
        if not isinstance(ch.new_quantity, int) or not 1 <= ch.new_quantity <= 5:
            out.append(f'Vorschlag Menge: {ch.new_quantity!r}')
        if ch.note is not None and (not isinstance(ch.note, str) or len(ch.note) > 500):
            out.append(f'Vorschlag Notiz: {type(ch.note).__name__}, {len(str(ch.note))} Zeichen')
    sa, ea = local_day(ag.rental_start_date), local_day(ag.rental_end_date)
    if sa is None or ea is None or ea < sa:
        out.append(f'Ausleihe danach: {ag.rental_start_date!r} bis {ag.rental_end_date!r}')
    elif ag.cart_item.rental_length != (ea - sa).days + 1:
        out.append(f'Dauer {ag.cart_item.rental_length} passt nicht zu {sa} bis {ea}')
    if not isinstance(ag.cart_item.quantity, int) or not 1 <= ag.cart_item.quantity <= 5:
        out.append(f'Menge der Ausleihe danach: {ag.cart_item.quantity!r}')
    return out


CHANGE_EXTRA = {'quantity': [2, 3, 5, 6, 100], 'note': ['x' * 500, 'x' * 501] + LONG_TEXT,
                'start': ['2026-12-01T10:00:00Z', (date.today() + timedelta(days=3 * 365 + 1)).isoformat()],
                'end': ['2026-12-01T10:00:00Z', (date.today() + timedelta(days=3 * 365 + 1)).isoformat()]}
for case_name, state in (('Aenderung vorschlagen (direkt, vor der Zusage)', STATE3), ('Aenderung vorschlagen (nach der Zusage)', ('accept', 'accept', 'both-accepted'))):
    set_agreement3(*state)
    fuzz(case_name, ('start', 'end', 'quantity', 'note'), change_base, lambda body: (lambda: anna.post(f'/rental/agreements/{AG3}/changes', json=body, headers=ah)),
         lambda response: change_problems(), reset_agreement3, extra=CHANGE_EXTRA)

proposal = [None]


def fresh_proposal():
    """Frischer offener Vorschlag der Mieterin; gibt dessen Nummer zurueck."""
    with app.app_context():
        reset_agreement3()
        start, end = next_days(2)
        change = RentalChange(agreement_id=AG3, proposed_by='user', old_start=ORIG3[0], old_end=ORIG3[1], old_quantity=ORIG3[2],
                              new_start=start, new_end=end, new_quantity=1, status='pending')
        db.session.add(change)
        db.session.commit()
        proposal[0] = change.id
    return proposal[0]


def answer_oracle(response):
    ch = RentalChange.query.get(proposal[0])
    out = [] if ch.status in ('pending', 'accepted', 'declined', 'withdrawn') else [f'Vorschlag-Status: {ch.status!r}']
    return out + change_problems()


set_agreement3('accept', 'accept', 'both-accepted')
for who_name, who_client, who_headers in (('Anbieter:in', max_, mh), ('Mieterin', anna, ah)):
    fuzz(f'Aenderung beantworten ({who_name})', ('action',), {'action': 'accept'},
         lambda body, c=who_client, h=who_headers: (lambda: c.post(f'/rental/changes/{fresh_proposal()}', json=body, headers=h)),
         answer_oracle, reset_agreement3, extra={'action': ['accept', 'decline', 'withdraw', 'ACCEPT']})


def ride_message_oracle(response):
    tid = response.json.get('thread_id') if isinstance(response.json, dict) else None
    msg = Message.query.filter_by(thread_id=tid).order_by(Message.id.desc()).first() if isinstance(tid, int) else None
    if msg is None:
        return [f'Antwort ohne Nachricht (thread_id {tid!r})']
    out = message_problems(msg, tid)
    if not any(item.get('kind') == 'agreement' and item.get('id') == AG3 for item in json.loads(msg.links or '[]')):
        out.append('Nachricht zur Ausleihe ohne Link-Karte der Ausleihe')
    return out


fuzz('Nachricht zur Ausleihe', ('content',), {'content': 'Wann holst du die Kamera ab?'},
     lambda body: (lambda: anna.post(f'/rental/agreements/{AG3}/messages', json=body, headers=ah)), ride_message_oracle, accept_requests,
     extra={'content': ['x' * 5000, 'x' * 5001] + LONG_TEXT})

# ------------------------------------------------------------------ weitere Felder beim Anlegen einer Anzeige
def equipment_base():
    counter[0] += 1
    return {**BASE, 'name': f'Feldprobe-Kamera W{counter[0]}'}


fuzz('Anzeige anlegen (weitere Felder)', ('owner_id', 'availability_type', 'who_may_request', 'listing_type', 'state', 'description', 'make', 'model', 'sub_type', 'address', 'delivery', 'country', 'serial_number'),
     equipment_base, lambda body: (lambda: max_.post('/equipment', json=body, headers=mh)), equipment_oracle,
     extra={'description': LONG_TEXT, 'availability_type': ['freely_rentable', 'with_owner', 'Freely'], 'who_may_request': ['all', 'verified', 'known', 'Known'],
            'listing_type': ['equipment', 'studio', 'location', 'Studio'],
            'make': ['x' * 80, 'x' * 81], 'state': ['x' * 60, 'x' * 61], 'owner_id': [str(MAX_OWNER), [MAX_OWNER], 2],
            'serial_number': ['SN-2026 0815', 'x' * 120, 'x' * 121]})

# ------------------------------------------------------------------ Zusage mit Wert und Kaution, Uebergabe mit Code (Paket 3, 7.11.2026)
from core import handover as handover_mod  # noqa: E402

s_t, e_t = [(date.today() + timedelta(days=d)).isoformat() for d in (12, 13)]   # vor den 40+ Tagen von next_days(): sonst kann die Anfrage als doppelt gelten
resp_t = anna.post('/direct/booking', json={'equipment_id': EQ_ID, 'user_id': ANNA, 'rental_start_date': s_t, 'rental_end_date': e_t, 'quantity': 1}, headers=ah)
AG_T = resp_t.json.get('id')


def terms_oracle(response):
    ag = db.session.get(RentalAgreement, AG_T)
    out = []
    for key in ('agreed_value_cents', 'agreed_deposit_cents'):
        v = getattr(ag, key)
        if v is not None and (not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 10 ** 9):
            out.append(f'{key}: {v!r}')
    if None not in (ag.agreed_value_cents, ag.agreed_deposit_cents) and ag.agreed_deposit_cents > ag.agreed_value_cents:
        out.append('Kaution hoeher als der Wert')
    if ag.agreed_value_cents is not None and ag.terms_set_at is None:
        out.append('Wert gespeichert, aber kein Zeitpunkt')
    return out


def reset_terms():
    ag = db.session.get(RentalAgreement, AG_T)
    ag.owner_decision, ag.owner_decided_at = 'pending', None
    ag.agreed_value_cents = ag.agreed_deposit_cents = ag.terms_set_at = None


fuzz('Zusage mit Wert und Kaution', ('owner_decision', 'agreed_value', 'agreed_deposit'), {'owner_decision': 'accept', 'agreed_value': 100, 'agreed_deposit': 20},
     lambda body: (lambda: max_.patch(f'/rental/agreements/{AG_T}', json=body, headers=mh)), terms_oracle, reset_terms,
     extra={'agreed_value': [0, 100, '1.200,50', '12,5', 1000000, 1000001], 'agreed_deposit': [0, 20, '25,5', 100000, 100001, 150]})

s_h, e_h = [(date.today() + timedelta(days=d)).isoformat() for d in (22, 23)]
resp_h = anna.post('/direct/booking', json={'equipment_id': EQ_ID, 'user_id': ANNA, 'rental_start_date': s_h, 'rental_end_date': e_h, 'quantity': 1}, headers=ah)
AG_H = resp_h.json.get('id')
with app.app_context():
    row_h = db.session.get(RentalAgreement, AG_H)
    row_h.agreement_status, row_h.owner_decision, row_h.user_decision = 'active', 'accept', 'accept'
    db.session.commit()
    GOOD_CODE = handover_mod.code_for(row_h)
LAST_CODE = [None]


def handover_oracle(response):
    ag = db.session.get(RentalAgreement, AG_H)
    out = []
    if ag.handover_verified not in (None, True):
        out.append(f'Uebergabe geprueft: {ag.handover_verified!r}')
    if ag.handover_verified is True and handover_mod.normalize(LAST_CODE[0]) != GOOD_CODE:
        out.append('als geprueft vermerkt, obwohl der Code nicht passt')
    if not isinstance(ag.handover_code_tries, int) or not 0 <= ag.handover_code_tries <= handover_mod.MAX_TRIES:
        out.append(f'Fehlversuche: {ag.handover_code_tries!r}')
    return out


def reset_handover():
    ag = db.session.get(RentalAgreement, AG_H)
    ag.handed_over_at = ag.handed_over_by = ag.handover_verified = None
    ag.handover_code_tries = 0


def handover_call(body):
    def call():
        LAST_CODE[0] = body.get('code')
        return max_.post(f'/rental/agreements/{AG_H}/handover', json=body, headers=mh)
    return call


fuzz('Uebergabe mit Code', ('code',), {'code': GOOD_CODE}, handover_call, handover_oracle, reset_handover,
     extra={'code': [GOOD_CODE, f'{GOOD_CODE[:3]} {GOOD_CODE[3:]}', int(GOOD_CODE), '000000', '12345', '1234567']})

# ------------------------------------------------------------------ Projekt anlegen
from core.project_fields import ACCENT_COLORS, NEED_STATUSES, PROJECT_PRIVACY, PROJECT_STATUSES  # noqa: E402
from models import Cart, ProjectEquipment  # noqa: E402

with app.app_context():
    KEEP_PROJECTS = {p.id for p in Project.query.all()}


def project_problems(pr):
    out = []
    if not isinstance(pr.title, str) or not pr.title.strip() or len(pr.title) > 150:
        out.append(f'Titel: {pr.title!r:.40}')
    if pr.status not in PROJECT_STATUSES:
        out.append(f'Status: {pr.status!r}')
    if pr.privacy not in PROJECT_PRIVACY:
        out.append(f'Sichtbarkeit: {pr.privacy!r}')
    if pr.accent_color is not None and pr.accent_color not in ACCENT_COLORS:
        out.append(f'Farbe: {pr.accent_color!r}')
    for key, limit in (('tagline', 160), ('genre', 80), ('description', 10000), ('tags', 300), ('result_description', 5000)):
        v = getattr(pr, key)
        if v is not None and (not isinstance(v, str) or len(v) > limit):
            out.append(f'{key}: {type(v).__name__}, {len(str(v))} Zeichen (Grenze {limit})')
    if pr.cover_image and not str(pr.cover_image).startswith('/uploads/'):
        out.append(f'Titelbild von fremder Adresse: {str(pr.cover_image)[:50]}')
    if pr.result_video_url and not str(pr.result_video_url).lower().startswith(('http://', 'https://')):
        out.append(f'Film-Link: {str(pr.result_video_url)[:50]}')
    if pr.is_published is not None and not isinstance(pr.is_published, bool):
        out.append(f'veroeffentlicht: {pr.is_published!r}')
    return out


def project_create_oracle(response):
    data = response.json if isinstance(response.json, dict) else {}
    pr = Project.query.get(data.get('id'))
    if pr is None:
        return ['Antwort ohne Projekt']
    out = project_problems(pr)
    if (pr.user_id, pr.owner_id) != (ANNA, None):
        out.append(f'Ersteller:in: Nutzer:in {pr.user_id}, Anbieter:in {pr.owner_id}')
    members = ProjectMember.query.filter_by(project_id=pr.id).all()
    if len(members) != 1 or members[0].permission_level != 'admin' or members[0].status not in ('active', None) or (members[0].user_id, members[0].owner_id) != (ANNA, None):
        out.append(f'Team nach dem Anlegen: {[(m.user_id, m.owner_id, m.permission_level, m.status) for m in members]}')
    elif members[0].role_display is not None and (not isinstance(members[0].role_display, str) or len(members[0].role_display) > 80):
        out.append(f'Eigene Rolle: {str(members[0].role_display)[:30]!r}')
    return out


def drop_new_projects():
    for p in Project.query.filter(Project.id.notin_(KEEP_PROJECTS)):
        for m in list(p.members):
            db.session.delete(m)
        db.session.delete(p)


def project_base():
    counter[0] += 1
    return {'title': f'Feldprobe-Film {counter[0]}', 'user_id': ANNA, 'description': 'Ein Kurzfilm', 'privacy': 'public', 'status': 'planning', 'genre': 'Drama',
            'tagline': 'Ein Dreh', 'creator_role': 'Regie', 'tags': 'kurzfilm, drama', 'accent_color': 'cyan'}


fuzz('Projekt anlegen', ('title', 'user_id', 'owner_id', 'description', 'privacy', 'status', 'genre', 'tagline', 'creator_role', 'tags', 'accent_color', 'is_published',
                         'cover_image', 'result_description', 'result_video_url'), project_base,
     lambda body: (lambda: anna.post('/projects', json=body, headers=ah)), project_create_oracle, drop_new_projects,
     extra={'title': ['x' * 150, 'x' * 151], 'privacy': list(PROJECT_PRIVACY), 'status': list(PROJECT_STATUSES), 'accent_color': list(ACCENT_COLORS),
            'description': LONG_TEXT, 'creator_role': ['x' * 80, 'x' * 81], 'is_published': [True, False, 'false'],
            'result_video_url': ['https://vimeo.com/123', 'http://x.de/a', 'ftp://x/y', 'javascript:alert(1)'],
            'cover_image': ['/uploads/project/x.png', 'https://fremd.example/uploads/project/x.png', '//fremd.example/x.png']})

# ------------------------------------------------------------------ Ausruestungs-Bedarf im Projekt
with app.app_context():
    need = ProjectEquipment(project_id=PID, equipment_id=EQ_ID, status='secured', for_dates='all')
    db.session.add(need)
    db.session.commit()
    PE = need.id
    KEEP_PE = {x.id for x in ProjectEquipment.query.filter_by(project_id=PID)}


def need_problems(pe):
    out = []
    for key, limit in (('description', 500), ('category', 80), ('location_hint', 200), ('for_dates', 200)):
        v = getattr(pe, key)
        if v is not None and (not isinstance(v, str) or len(v) > limit):
            out.append(f'{key}: {type(v).__name__}, {len(str(v))} Zeichen (Grenze {limit})')
    if pe.status not in NEED_STATUSES:
        out.append(f'Status: {pe.status!r}')
    if pe.equipment_id is not None and Equipment.query.get(pe.equipment_id) is None:
        out.append(f'Anzeige {pe.equipment_id} gibt es nicht')
    return out


def new_needs():
    return ProjectEquipment.query.filter(ProjectEquipment.project_id == PID, ProjectEquipment.id.notin_(KEEP_PE))


def drop_new_needs():
    for x in new_needs():
        db.session.delete(x)


NEED_FIELDS = {'equipment_id': EQ_ID, 'description': 'Kamera mit Stativ', 'category': 'Kamera', 'location_hint': 'Köln', 'for_dates': 'all', 'status': 'needed'}
NEED_EXTRA = {'status': list(NEED_STATUSES), 'description': ['x' * 500, 'x' * 501], 'for_dates': ['x' * 200, 'x' * 201], 'equipment_id': [str(EQ_ID), EQ_ID]}
fuzz('Bedarf anlegen (Ausruestung)', tuple(NEED_FIELDS), NEED_FIELDS, lambda body: (lambda: anna.post(f'/project/{PID}/equipment', json=body, headers=ah)),
     lambda response: [p for x in new_needs() for p in need_problems(x)], drop_new_needs, extra=NEED_EXTRA)


def reset_need():
    x = ProjectEquipment.query.get(PE)
    x.equipment_id, x.status, x.description, x.category, x.location_hint, x.for_dates = EQ_ID, 'secured', None, None, None, 'all'
    drop_new_needs()


fuzz('Bedarf aendern (Ausruestung)', tuple(NEED_FIELDS), NEED_FIELDS, lambda body: (lambda: anna.patch(f'/project/{PID}/equipment/{PE}', json=body, headers=ah)),
     lambda response: need_problems(ProjectEquipment.query.get(PE)), reset_need, extra=NEED_EXTRA)

# ------------------------------------------------------------------ Projekt verlaengert / Rollen und Ausruestung neu anfragen
with app.app_context():
    team_crew = ProjectCrew(project_id=PID, role_name='Ton', kind='crew', department='ton', status='requested', user_id=PARTNER)
    db.session.add(team_crew)
    db.session.commit()
    CREW2 = team_crew.id
    CART_MAX = max([c.id for c in Cart.query.all()] or [0])
    MSG_MAX = max([m.id for m in Message.query.all()] or [0])


def new_messages_from_me():
    return Message.query.filter(Message.id > MSG_MAX).order_by(Message.id).all()


def extension_oracle(response):
    out = []
    for msg in new_messages_from_me():
        if norm_key((msg.user_type, msg.sender_id)) in ANNA_KEYS:
            out += message_problems(msg, msg.thread_id)
    return out


fuzz('Projekt verlaengern (benachrichtigen)', ('notify', 'new_end_date', 'user_id', 'owner_id'), {'notify': 'all', 'new_end_date': '2027-01-31', 'user_id': ANNA},
     lambda body: (lambda: anna.post(f'/project/{PID}/notify-extension', json=body, headers=ah)), extension_oracle, accept_requests,
     extra={'notify': ['all', 'equipment', 'crew', 'none'], 'new_end_date': ['2027-01-31', '2026-02-30', '31.01.2027']})


def rerequest_oracle(response):
    out = []
    for cart in Cart.query.filter(Cart.id > CART_MAX):
        name = cart.cart_name
        if not isinstance(name, str) or not name.strip() or len(name) > 200:
            out.append(f'Sammelbestellung: {type(name).__name__}, {len(str(name))} Zeichen')
    return out + extension_oracle(response)


ID_LISTS = [[PE, PE], [str(PE)], [[PE]], [None], 'abc', 5, {'a': 1}, [2 ** 63], [-1], list(range(1, 400))]
fuzz('Projekt neu anfragen', ('mode', 'equipment_pe_ids', 'crew_pc_ids', 'collection_name', 'user_id', 'owner_id'),
     {'mode': 'cherry-pick', 'equipment_pe_ids': [PE], 'crew_pc_ids': [CREW2], 'user_id': ANNA, 'collection_name': 'Probe-Sammelbestellung'},
     lambda body: (lambda: anna.post(f'/project/{PID}/re-request', json=body, headers=ah)), rerequest_oracle, accept_requests,
     extra={'mode': ['all', 'cherry-pick'], 'equipment_pe_ids': ID_LISTS, 'crew_pc_ids': ID_LISTS, 'collection_name': ['x' * 120, 'x' * 121] + LONG_TEXT})

# ------------------------------------------------------------------ Kollaboration, Verantwortung, Aufgaben, Bewerbung (Fortsetzung 6.11.2026)
from core.responsibility import is_member  # noqa: E402
from models import Collaboration, ProjectApplication, ProjectResponsibility, ProjectTask  # noqa: E402

with app.app_context():
    COLLAB_BEFORE = {c.id for c in Collaboration.query.all()}
    KEEP_RESP = {r.id for r in ProjectResponsibility.query.all()}
    task_row = ProjectTask(project_id=PID, title='Kabel prüfen')
    open_role = ProjectCrew(project_id=PID, role_name='Maske', kind='crew', department='kostuem_maske', status='needed')
    open_need = ProjectEquipment(project_id=PID, equipment_id=None, description='Stativ', category='Kamera', status='needed', for_dates='all')
    db.session.add_all([task_row, open_role, open_need])
    db.session.commit()
    TASK, OPEN_ROLE, OPEN_NEED = task_row.id, open_role.id, open_need.id
    KEEP_TASKS = {t.id for t in ProjectTask.query.filter_by(project_id=PID)}
    KEEP_APPS = {a.id for a in ProjectApplication.query.all()}


def collab_oracle(response):
    out = []
    for c in Collaboration.query.filter(Collaboration.id.notin_(COLLAB_BEFORE)):
        for kind, pid in ((c.requester_type, c.requester_id), (c.target_type, c.target_id)):
            if kind not in ('user', 'owner') or person_row(kind, pid) is None:
                out.append(f'Verbindung mit einer Person, die es nicht gibt: {kind}:{pid}')
            elif norm_key((kind, pid)) not in ANNA_KEYS:
                reason = unreachable(kind, pid)
                if reason:
                    out.append(f'Verbindungsanfrage an: {reason}')
        if (c.requester_type, c.requester_id) == (c.target_type, c.target_id):
            out.append('Verbindung mit sich selbst')
    return out


def drop_collabs():
    for c in Collaboration.query.filter(Collaboration.id.notin_(COLLAB_BEFORE)):
        db.session.delete(c)


fuzz('Kollaboration anfragen', ('target_type', 'target_id'), {'target_type': 'user', 'target_id': PARTNER},
     lambda body: (lambda: anna.post('/collaborations', json=body, headers=ah)), collab_oracle, drop_collabs,
     extra={'target_id': GONE + UNCONFIRMED + [1, ANNA, str(PARTNER)], 'target_type': ['owner', 'admin']})


def responsibility_oracle(response):
    out = []
    project = Project.query.get(PID)
    for r in ProjectResponsibility.query.filter(ProjectResponsibility.id.notin_(KEEP_RESP)):
        if r.project_id != PID:
            out.append(f'Projekt {r.project_id} statt {PID}')
        if not isinstance(r.percent, int) or not 0 <= r.percent <= 100:
            out.append(f'Prozent: {r.percent!r}')
        if r.status != 'proposed':
            out.append(f'Status: {r.status!r}')
        if r.note is not None and (not isinstance(r.note, str) or len(r.note) > 300):
            out.append(f'Notiz: {type(r.note).__name__}, {len(str(r.note))} Zeichen')
        if r.person_type not in ('user', 'owner') or person_row(r.person_type, r.person_id) is None or not is_member(project, (r.person_type, r.person_id)):
            out.append(f'Anteil an jemanden ausserhalb des Teams: {r.person_type}:{r.person_id}')
    return out


def drop_responsibilities():
    for r in ProjectResponsibility.query.filter(ProjectResponsibility.id.notin_(KEEP_RESP)):
        db.session.delete(r)


fuzz('Verantwortung vorschlagen', ('pe_id', 'person', 'person.type', 'person.id', 'percent', 'note'),
     {'pe_id': PE, 'person': {'type': 'user', 'id': PARTNER}, 'percent': 20, 'note': 'Kamera gemeinsam'},
     lambda body: (lambda: anna.post(f'/project/{PID}/responsibility', json=body, headers=ah)), responsibility_oracle, drop_responsibilities,
     extra={'percent': [0, 1, 100, 101, 50.0, '50'], 'pe_id': [str(PE), 0], 'person.id': [str(PARTNER), ANNA, INVITEE, 2 ** 40], 'person.type': ['owner'],
            'note': ['x' * 300, 'x' * 301] + LONG_TEXT})


def task_problems(t):
    out = []
    if not isinstance(t.title, str) or not t.title.strip() or len(t.title) > 200:
        out.append(f'Titel: {t.title!r:.40}')
    if t.notes is not None and (not isinstance(t.notes, str) or len(t.notes) > 2000):
        out.append(f'Notiz: {type(t.notes).__name__}, {len(str(t.notes))} Zeichen')
    if t.due_date is not None and not date(1990, 1, 1) <= t.due_date <= date(date.today().year + 10, 12, 31):
        out.append(f'Faelligkeit: {t.due_date}')
    project = Project.query.get(PID)
    for kind, pid in (('user', t.assigned_user_id), ('owner', getattr(t, 'assigned_owner_id', None))):
        if pid and not is_member(project, (kind, pid)):
            out.append(f'Aufgabe an jemanden ausserhalb des Teams: {kind}:{pid}')
    return out


def new_tasks():
    return ProjectTask.query.filter(ProjectTask.project_id == PID, ProjectTask.id.notin_(KEEP_TASKS))


def drop_new_tasks():
    for t in new_tasks():
        db.session.delete(t)


TASK_FIELDS = {'title': 'Akkus laden', 'notes': 'Bis Freitag', 'due_date': (date.today() + timedelta(days=14)).isoformat(), 'assigned_user_id': PARTNER}
TASK_EXTRA = {'due_date': ['1900-01-01', '9999-12-31', '1989-12-31', '2026-13-01'], 'assigned_user_id': [INVITEE, ANNA, 2 ** 40, GONE[0] if GONE else 1],
              'assigned_owner_id': [MAX_OWNER, OTHER_OWNER], 'notes': ['x' * 2000, 'x' * 2001], 'title': ['x' * 200, 'x' * 201]}
fuzz('Aufgabe anlegen', tuple(TASK_FIELDS) + ('assigned_owner_id', 'is_done'), TASK_FIELDS,
     lambda body: (lambda: anna.post(f'/project/{PID}/tasks', json=body, headers=ah)),
     lambda response: [p for t in new_tasks() for p in task_problems(t)], drop_new_tasks, extra=TASK_EXTRA)


def reset_task():
    t = ProjectTask.query.get(TASK)
    t.title, t.notes, t.due_date, t.assigned_user_id, t.is_done = 'Kabel prüfen', None, None, None, False
    if hasattr(t, 'assigned_owner_id'):
        t.assigned_owner_id = None


fuzz('Aufgabe aendern', tuple(TASK_FIELDS) + ('assigned_owner_id', 'is_done'), TASK_FIELDS,
     lambda body: (lambda: anna.patch(f'/project/{PID}/task/{TASK}', json=body, headers=ah)), lambda response: task_problems(ProjectTask.query.get(TASK)),
     reset_task, extra=TASK_EXTRA)


def application_oracle(response):
    out = []
    for a in ProjectApplication.query.filter(ProjectApplication.id.notin_(KEEP_APPS)):
        if a.project_id != PID:
            out.append(f'Projekt {a.project_id} statt {PID}')
        if bool(a.project_crew_id) == bool(a.project_equipment_id):
            out.append(f'Rolle {a.project_crew_id}, Bedarf {a.project_equipment_id}: genau eins erwartet')
        if a.project_crew_id and ProjectCrew.query.filter_by(id=a.project_crew_id, project_id=PID).first() is None:
            out.append('Rolle gehoert nicht zum Projekt')
        if a.project_equipment_id and ProjectEquipment.query.filter_by(id=a.project_equipment_id, project_id=PID).first() is None:
            out.append('Bedarf gehoert nicht zum Projekt')
        if a.message is not None and (not isinstance(a.message, str) or len(a.message) > 1000):
            out.append(f'Nachricht: {type(a.message).__name__}, {len(str(a.message))} Zeichen')
        if bool(a.applicant_user_id) == bool(a.applicant_owner_id):
            out.append(f'Bewerber:in: Nutzer:in {a.applicant_user_id}, Anbieter:in {a.applicant_owner_id}')
        if a.status != 'pending':
            out.append(f'Status: {a.status!r}')
    return out


def drop_applications():
    for a in ProjectApplication.query.filter(ProjectApplication.id.notin_(KEEP_APPS)):
        db.session.delete(a)


for case_name, base_body in (('Bewerbung auf Rolle', {'project_crew_id': OPEN_ROLE, 'message': 'Ich hätte Zeit'}),
                             ('Bewerbung auf Bedarf', {'project_equipment_id': OPEN_NEED, 'message': 'Ich habe ein Stativ'})):
    fuzz(case_name, ('project_crew_id', 'project_equipment_id', 'message', 'offered_equipment_id'), base_body,
         lambda body: (lambda: anna.post(f'/project/{PID}/applications', json=body, headers=ah)), application_oracle, drop_applications,
         extra={'message': ['x' * 1000, 'x' * 1001], 'project_crew_id': [str(OPEN_ROLE), OPEN_ROLE, CREW], 'project_equipment_id': [str(OPEN_NEED), OPEN_NEED, PE]})

# ------------------------------------------------------------------ Melden (Person, Anzeige, Inhalt) -- 6.11.2026
from core import moderation  # noqa: E402
from models import Report  # noqa: E402
from routes.reports import REPORT_CATEGORIES  # noqa: E402

with app.app_context():
    REPORTS_KEEP = {r.id for r in Report.query.all()}
    chat = Thread(subject=None, source='profile')
    db.session.add(chat)
    db.session.flush()
    db.session.add_all([ThreadParticipant(thread_id=chat.id, participant_type='user', participant_id=ANNA),
                        ThreadParticipant(thread_id=chat.id, participant_type='user', participant_id=PARTNER)])
    foreign = Message(thread_id=chat.id, sender_id=PARTNER, recipient_id=ANNA, user_type='user', content='Das ist eine Testnachricht', message_status='Delivered')
    db.session.add(foreign)
    db.session.commit()
    FOREIGN_MSG = foreign.id


def report_problems():
    out = []
    for r in Report.query.filter(Report.id.notin_(REPORTS_KEEP)):
        if r.category not in REPORT_CATEGORIES and r.category not in moderation.CONTENT_CATEGORIES:
            out.append(f'Kategorie: {r.category!r}')
        if r.report_type not in ('person', 'equipment', 'rental', 'project', 'review', 'place_review', 'content'):
            out.append(f'Art: {r.report_type!r}')
        if r.description is not None and (not isinstance(r.description, str) or len(r.description) > 2000):
            out.append(f'Beschreibung: {type(r.description).__name__}, {len(str(r.description))} Zeichen')
        if (r.reporter_type, r.reporter_id) != ('user', ANNA):
            out.append(f'Melder:in: {r.reporter_type}:{r.reporter_id}')
        if r.status != 'pending':
            out.append(f'Status: {r.status!r}')
        for key in ('reported_user_id', 'reported_owner_id', 'reported_equipment_id', 'reported_agreement_id', 'target_id'):
            v = getattr(r, key)
            if v is not None and (not isinstance(v, int) or isinstance(v, bool)):
                out.append(f'{key}: {v!r}')
        if r.reported_user_id == ANNA:
            out.append('Meldung gegen sich selbst')
        try:
            json.loads(r.snapshot or '{}')
        except ValueError:
            out.append('Snapshot ist kein JSON')
    return out


def drop_reports():
    for r in Report.query.filter(Report.id.notin_(REPORTS_KEEP)):
        db.session.delete(r)
    m = db.session.get(Message, FOREIGN_MSG)
    m.hidden_by_reports_at = None


REPORT_EXTRA = {'category': list(REPORT_CATEGORIES), 'description': ['x' * 2000, 'x' * 2001] + LONG_TEXT,
                'report_type': ['person', 'equipment', 'rental', 'project', 'review', 'place_review', 'content']}
fuzz('Person melden', ('reporter_id', 'reporter_type', 'report_type', 'category', 'description', 'reported_user_id', 'reported_owner_id'),
     {'reporter_id': ANNA, 'reporter_type': 'user', 'report_type': 'person', 'category': 'harassment', 'description': 'Hat mich beleidigt', 'reported_user_id': PARTNER},
     lambda body: (lambda: anna.post('/report', json=body, headers=ah)), lambda response: report_problems(), drop_reports,
     extra={**REPORT_EXTRA, 'reported_user_id': [str(PARTNER), ANNA, INVITEE] + GONE})
fuzz('Anzeige melden', ('reported_equipment_id', 'category', 'description'),
     {'reporter_id': ANNA, 'reporter_type': 'user', 'report_type': 'equipment', 'category': 'fake_listing', 'description': 'Sieht gefaelscht aus', 'reported_equipment_id': EQ_ID},
     lambda body: (lambda: anna.post('/report', json=body, headers=ah)), lambda response: report_problems(), drop_reports,
     extra={**REPORT_EXTRA, 'reported_equipment_id': [str(EQ_ID), EQ_ID]})
fuzz('Inhalt melden', ('kind', 'item_id', 'category', 'description'), {'kind': 'direct', 'item_id': FOREIGN_MSG, 'category': 'harassment', 'description': 'Beleidigung'},
     lambda body: (lambda: anna.post('/report/content', json=body, headers=ah)), lambda response: report_problems(), drop_reports,
     extra={'kind': list(moderation.CONTENT_KINDS), 'item_id': [str(FOREIGN_MSG), FOREIGN_MSG], 'category': list(moderation.CONTENT_CATEGORIES),
            'description': ['x' * 2000, 'x' * 2001] + LONG_TEXT})

# ------------------------------------------------------------------ Kontakt, Feedback, Statistik, CSP, Institutionen, Fall-Notiz, Admin-Massnahmen -- 6.11.2026 (I37)
import re  # noqa: E402
from core import org_domains, org_rules  # noqa: E402
from core.orgs import KINDS as ORG_KINDS, ROLES as ORG_ROLES, visibility_of  # noqa: E402
from core.uploads import is_own_image_url  # noqa: E402
from models import AnalyticsEvent, CaseNote, FeedbackSubmission, OrgDomain, OrgMember, Organization  # noqa: E402
from routes.misc import MAX_EVENT_DATA, REFERENCE_RE, _TOKEN_SEGMENT  # noqa: E402
from routes.orgs import ACCENT_COLORS as ORG_COLORS, LENDING, LOCATION_MODES, MEMBER_LIST_MODES, STATES, VISIBILITY as ORG_VISIBILITY  # noqa: E402

guest = app.test_client()
invitee, ih = client('user', INVITEE)
with app.app_context():
    ADMIN_ID = User.query.filter_by(is_admin=True, anonymized_at=None).first().id
adm, adh = client('admin', ADMIN_ID)
EMAIL_RE = re.compile(r'^[^@\s]+@[^@\s]+\.[^@\s]+$')
PAGE_RE = re.compile(r'^(/(?![/\\])[^\s]*|https?://[^\s]+)$')
ALLOWED_EVENTS = {'page_view', 'equipment_view', 'location_view', 'search', 'login', 'registration', 'message_sent', 'rental_request'}
MARK = {'feedback': 0, 'event': 0, 'note': 0}


def mark_new():
    """Merkt die hoechste Nummer je Tabelle: das Orakel prueft nur, was der letzte Aufruf neu angelegt hat."""
    MARK['feedback'] = db.session.query(db.func.max(FeedbackSubmission.id)).scalar() or 0
    MARK['event'] = db.session.query(db.func.max(AnalyticsEvent.id)).scalar() or 0
    MARK['note'] = db.session.query(db.func.max(CaseNote.id)).scalar() or 0


with app.app_context():
    mark_new()


def submission_problems(categories):
    out = []
    for f in FeedbackSubmission.query.filter(FeedbackSubmission.id > MARK['feedback']):
        if not isinstance(f.message, str) or not f.message.strip() or len(f.message) > 5000:
            out.append(f'Nachricht: {type(f.message).__name__}, {len(str(f.message))} Zeichen')
        if f.category not in categories:
            out.append(f'Kategorie: {f.category!r}')
        if f.contact_email is not None and (not EMAIL_RE.match(f.contact_email) or len(f.contact_email) > 254):
            out.append(f'E-Mail: {f.contact_email!r:.40}')
        for name, limit in (('subject', 200), ('contact_name', 100)):
            v = getattr(f, name)
            if v is not None and (not isinstance(v, str) or len(v) > limit or '\n' in v):
                out.append(f'{name}: {str(v)!r:.40}')
        if f.reference is not None and not REFERENCE_RE.match(f.reference):
            out.append(f'Bezug: {f.reference!r:.40}')
        if f.page_url is not None and (not PAGE_RE.match(f.page_url) or len(f.page_url) > 500):
            out.append(f'Seite: {f.page_url!r:.40}')
        for name in ('user_id', 'owner_id'):
            v = getattr(f, name)
            if v is not None and (not isinstance(v, int) or isinstance(v, bool)):
                out.append(f'{name}: {v!r}')
    return out


def event_problems():
    out = []
    for e in AnalyticsEvent.query.filter(AnalyticsEvent.id > MARK['event']):
        if e.event_type not in ALLOWED_EVENTS:
            out.append(f'Typ: {e.event_type!r}')
        if e.event_data is not None and (not isinstance(e.event_data, str) or len(e.event_data) > MAX_EVENT_DATA or _TOKEN_SEGMENT.search(e.event_data)):
            out.append(f'Daten: {str(e.event_data)!r:.50}')
        if e.session_id is not None and (not isinstance(e.session_id, str) or len(e.session_id) > 64):
            out.append(f'Sitzung: {len(str(e.session_id))} Zeichen')
    return out


CONTACT = {'subject': 'Frage zur Ausleihe', 'name': 'Anna', 'message': 'Hallo, ich habe eine Frage.', 'email': 'anna@example.org'}
CONTACT_EXTRA = {'subject': ['x' * 200, 'x' * 201, 'zwei\nZeilen'], 'name': ['x' * 100, 'x' * 101], 'message': ['x' * 5000, 'x' * 5001, '   ', 'Zeile1\nZeile2'],
                 'email': ['a@b.de', 'a@b', 'a b@c.de', 'x' * 250 + '@b.de', ' a@b.de '],
                 'reference': ['report:12', 'org:3', 'x:1', 'report:abc', 'report:12345678901', 'report:1\n'], 'appeal': [True, 'ja', 1]}
fuzz('Kontaktformular (Gast)', ('subject', 'name', 'message', 'email', 'reference', 'appeal'), CONTACT,
     lambda body: (lambda: guest.post('/contact/form', json=body)), lambda response: submission_problems(('contact', 'appeal')), mark_new, extra=CONTACT_EXTRA)
fuzz('Kontaktformular (angemeldet)', ('subject', 'message', 'reference'), {k: v for k, v in CONTACT.items() if k != 'email'},
     lambda body: (lambda: anna.post('/contact/form', json=body, headers=ah)), lambda response: submission_problems(('contact', 'appeal')), mark_new, extra=CONTACT_EXTRA)
fuzz('Feedback', ('message', 'category', 'page_url', 'contact_email'),
     {'message': 'Der Knopf geht nicht', 'category': 'bug', 'page_url': '/equipment', 'contact_email': 'anna@example.org'},
     lambda body: (lambda: guest.post('/feedback', json=body)), lambda response: submission_problems(('bug', 'idea', 'other')), mark_new,
     extra={'message': ['x' * 5000, 'x' * 5001], 'category': ['bug', 'idea', 'other', 'Bug'],
            'page_url': ['/x', '//evil.de', 'javascript:alert(1)', 'https://example.org/a', 'http://a b', '/a b', '/' + 'x' * 600, '/\\evil'],
            'contact_email': ['a@b.de', 'a@b', 'x' * 300]})
fuzz('Statistik-Ereignis', ('event_type', 'event_data', 'session_id'), {'event_type': 'page_view', 'event_data': '/equipment', 'session_id': 'abc123'},
     lambda body: (lambda: guest.post('/analytics/event', json=body)), lambda response: event_problems(), mark_new,
     extra={'event_type': sorted(ALLOWED_EVENTS), 'session_id': ['y' * 64, 'y' * 65],
            'event_data': ['x' * 1000, 'x' * 1001, '/reset/abcdefghijklmnopqrstuv', {'url': '/p/abcdefghijklmnopqrstuvwxyz'}, ['/a/abcdefghijklmnop']]})
fuzz('CSP-Meldung', ('csp-report.blocked-uri', 'csp-report.source-file', 'csp-report.effective-directive', 'csp-report.document-uri'),
     {'csp-report': {'blocked-uri': 'https://evil.example/x.js', 'source-file': 'https://example.org/app.js', 'effective-directive': 'script-src', 'document-uri': 'https://example.org/start'}},
     lambda body: (lambda: guest.post('/csp-report', json=body)), lambda response: [], None,
     extra={'csp-report.blocked-uri': ['inline', 'eval', 'data', 'https://a.b/c?d#e'], 'csp-report.document-uri': ['https://example.org/reset/abcdefghijklmnopqrstuv?x=1']})

with app.app_context():
    org = Organization(name='Feldprobe Medienlabor', slug='feldprobe-medienlabor', kind='verein', city='Köln', created_by_type='user', created_by_id=ANNA,
                       status='active', description='Wir verleihen Kameras an Studierende.', invite_token='feldprobe-einladung-0123456789', join_policy='request')
    pending = Organization(name='Feldprobe Bewerbung', slug='feldprobe-bewerbung', kind='schule', city='Köln', created_by_type='user', created_by_id=INVITEE,
                           status='pending', description='Eine Schule mit Film-AG, die Technik teilen moechte.',
                           application=json.dumps({'city': 'Köln', 'state': 'Nordrhein-Westfalen', 'street': 'Hauptstr. 1', 'postal_code': '50667',
                                                   'lending': 'internal', 'kind': 'schule'}))
    db.session.add_all([org, pending])
    db.session.flush()
    db.session.add(OrgMember(org_id=org.id, person_type='user', person_id=ANNA, role='owner', status='active'))
    db.session.add(OrgMember(org_id=org.id, person_type='user', person_id=PARTNER, role='member', status='active'))
    db.session.commit()
    ORG_ID, PENDING_ID, ORG_SLUG, ORG_TOKEN = org.id, pending.id, org.slug, org.invite_token
    ORG_COLUMNS = [c.key for c in Organization.__table__.columns if c.key != 'id']
    ORG_SNAP = {o.id: {k: getattr(o, k) for k in ORG_COLUMNS} for o in (org, pending)}
    MEMBER_SNAP = {m.id: (m.person_type, m.person_id, m.role, m.status) for m in OrgMember.query.filter_by(org_id=org.id)}
    PARTNER_MEMBER = next(i for i, v in MEMBER_SNAP.items() if v[1] == PARTNER)


def reset_orgs():
    """Beide Test-Institutionen, ihre Mitglieder und Domains auf den Anfangsstand; Bewerbungen und Beitritte aus der Sonde weg."""
    for oid, snap in ORG_SNAP.items():
        o = db.session.get(Organization, oid)
        for k, v in snap.items():
            setattr(o, k, v)
    for m in OrgMember.query.filter_by(org_id=ORG_ID):
        if m.id not in MEMBER_SNAP:
            db.session.delete(m)
    for mid, (ptype, pid, role, status) in MEMBER_SNAP.items():
        m = db.session.get(OrgMember, mid)
        if m is None:
            m = OrgMember(id=mid, org_id=ORG_ID, person_type=ptype, person_id=pid)
            db.session.add(m)
        m.role, m.status = role, status
        m.briefed_at = m.domain_email = m.domain_email_pending = m.domain_confirmed_at = m.reconfirm_sent_at = None
    for d in OrgDomain.query.filter_by(org_id=ORG_ID):
        db.session.delete(d)
    for o in Organization.query.filter(Organization.created_by_id == ANNA, Organization.status == 'pending'):
        db.session.delete(o)


def org_problems(oid=None):
    o = db.session.get(Organization, oid or ORG_ID)
    out = []
    if not isinstance(o.name, str) or not 3 <= len(o.name) <= 80:
        out.append(f'Name: {o.name!r:.40}')
    if o.kind not in ORG_KINDS:
        out.append(f'Art: {o.kind!r}')
    for key, limit in (('description', 2000), ('city', 80), ('website', 200), ('logo_url', 300), ('cover_image', 300), ('tagline', 120), ('pickup_info', 300)):
        v = getattr(o, key)
        if v is not None and (not isinstance(v, str) or len(v) > limit or v == ''):
            out.append(f'{key}: {str(v)!r:.40}')
    for key in ('logo_url', 'cover_image'):
        if getattr(o, key) and not is_own_image_url(getattr(o, key)):
            out.append(f'{key}: fremde Adresse')
    if o.website and not re.match(r'^https?://\S+$', o.website):
        out.append(f'website: {o.website!r:.40}')
    for key, allowed in (('visibility', ORG_VISIBILITY), ('accent_color', ORG_COLORS), ('location_visibility', LOCATION_MODES), ('member_list', MEMBER_LIST_MODES)):
        v = getattr(o, key)
        if v is not None and v not in allowed:
            out.append(f'{key}: {v!r:.40}')
    if o.join_policy not in ('invite', 'request'):
        out.append(f'join_policy: {o.join_policy!r}')
    if o.booking_approval not in ('manager', 'auto'):
        out.append(f'booking_approval: {o.booking_approval!r}')
    if o.rules_mode not in org_rules.MODES:
        out.append(f'rules_mode: {o.rules_mode!r}')
    for key in ('links_json', 'rules_json'):
        raw = getattr(o, key)
        if raw is None:
            continue
        try:
            parsed = json.loads(raw)
        except ValueError:
            out.append(f'{key}: kein JSON')
            continue
        if key == 'links_json' and not (isinstance(parsed, list) and all(isinstance(x, dict) for x in parsed)):
            out.append('links_json: keine Liste von Links')
        if key == 'rules_json' and not isinstance(parsed, dict):
            out.append('rules_json: kein Objekt')
    for key in ('listed', 'show_member_count', 'search_visible'):
        v = getattr(o, key)
        if v is not None and not isinstance(v, bool):
            out.append(f'{key}: {v!r}')
    if o.search_visible and visibility_of(o) != 'public':
        out.append('Suchmaschinen sehen eine nicht oeffentliche Institution')
    return out


def member_problems():
    out = []
    rows = OrgMember.query.filter_by(org_id=ORG_ID).all()
    for m in rows:
        if m.role not in ORG_ROLES:
            out.append(f'Rolle: {m.role!r}')
        if m.status not in ('active', 'requested', 'blocked'):
            out.append(f'Status: {m.status!r}')
    owners = [m for m in rows if m.role == 'owner' and m.status == 'active']
    if len(owners) != 1:
        out.append(f'{len(owners)} Gruender:innen')
    return out


def domain_problems():
    out = []
    for d in OrgDomain.query.filter_by(org_id=ORG_ID):
        labels = d.domain.split('.') if isinstance(d.domain, str) else []
        if len(labels) < 2 or len(d.domain) > 253 or d.domain != d.domain.lower() or not all(org_domains._LABEL.match(p) for p in labels):
            out.append(f'Domain: {d.domain!r:.50}')
        if not isinstance(d.include_subdomains, bool):
            out.append(f'include_subdomains: {d.include_subdomains!r}')
    return out


def application_problems():
    out = []
    for o in Organization.query.filter(Organization.created_by_id == ANNA, Organization.status == 'pending'):
        try:
            a = json.loads(o.application or '{}')
        except ValueError:
            out.append('Bewerbung ist kein JSON')
            continue
        if o.kind not in ORG_KINDS:
            out.append(f'Art: {o.kind!r}')
        if a.get('state') not in STATES:
            out.append(f'Bundesland: {a.get("state")!r:.30}')
        if not re.fullmatch(r'\d{5}', str(a.get('postal_code')), re.ASCII):
            out.append(f'PLZ: {a.get("postal_code")!r:.20}')
        if not EMAIL_RE.match(str(a.get('contact_email'))):
            out.append(f'E-Mail: {a.get("contact_email")!r:.40}')
        if a.get('lending') not in LENDING:
            out.append(f'Verleih: {a.get("lending")!r:.20}')
        for key in ('expected_members', 'expected_items'):
            v = a.get(key)
            if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v <= 100000:
                out.append(f'{key}: {v!r:.20}')
        for key, lo, hi in (('name', 3, 80), ('city', 2, 80), ('street', 3, 120), ('contact_role', 2, 80), ('description', 30, 1500)):
            v = o.name if key == 'name' else a.get(key)
            if not isinstance(v, str) or not lo <= len(v) <= hi:
                out.append(f'{key}: {str(v)!r:.40}')
        if not o.slug or not re.fullmatch(r'[a-z0-9-]+', o.slug):
            out.append(f'Kurzname: {o.slug!r:.40}')
    return out


def note_problems():
    out = []
    for n in CaseNote.query.filter(CaseNote.id > MARK['note']):
        if not isinstance(n.body, str) or not n.body.strip() or len(n.body) > 2000:
            out.append(f'Text: {type(n.body).__name__}, {len(str(n.body))} Zeichen')
        if n.visibility not in ('internal', 'parties'):
            out.append(f'Sichtbarkeit: {n.visibility!r}')
    return out


def reset_all():
    reset_orgs()
    mark_new()


ORG_FIELDS = ('name', 'kind', 'city', 'description', 'website', 'tagline', 'pickup_info', 'logo_url', 'cover_image', 'links', 'accent_color', 'visibility',
              'join_policy', 'booking_approval', 'new_invite_link', 'rules_mode', 'location_visibility', 'location_public', 'listed', 'show_member_count',
              'search_visible', 'member_list')
ORG_EXTRA = {'accent_color': list(ORG_COLORS), 'visibility': list(ORG_VISIBILITY), 'kind': list(ORG_KINDS), 'join_policy': ['invite', 'request'],
             'booking_approval': ['manager', 'auto'], 'rules_mode': list(org_rules.MODES), 'location_visibility': list(LOCATION_MODES),
             'member_list': list(MEMBER_LIST_MODES), 'description': ['x' * 2000, 'x' * 2001, 'Absatz 1\n\nAbsatz 2'], 'city': ['x' * 80, 'x' * 81],
             'tagline': ['x' * 120, 'x' * 121], 'pickup_info': ['x' * 300, 'x' * 301], 'name': ['Ab', 'Abc', 'x' * 80, 'x' * 81, '  Neuer   Name  '],
             'website': ['example.org', 'https://example.org', 'javascript:alert(1)', 'ftp://x.de', 'a b.de'],
             'logo_url': ['/uploads/x/y.png', 'https://evil.example/a.png'], 'cover_image': ['/uploads/x/y.png', 'https://evil.example/a.png'],
             'links': [[{'url': 'https://youtube.com/watch?v=x', 'type': 'youtube'}], [{'url': 5}], [[]], 'abc', [{}] * 30, [{'url': 'javascript:alert(1)', 'type': 'other'}]]}
fuzz('Institution aendern', ORG_FIELDS, {}, lambda body: (lambda: anna.patch(f'/orgs/{ORG_SLUG}', json=body, headers=ah)), lambda response: org_problems(), reset_all, extra=ORG_EXTRA)
fuzz('Institution Regeln', ('rules',), {'rules_mode': 'custom'}, lambda body: (lambda: anna.patch(f'/orgs/{ORG_SLUG}', json=body, headers=ah)), lambda response: org_problems(), reset_all,
     extra={'rules': [{}, {'a': 1}, [], {'briefing': True}, {'min_age': 18}]})
fuzz('Institution Mitglied', ('action', 'role'), {'action': 'role', 'role': 'manager'},
     lambda body: (lambda: anna.patch(f'/orgs/{ORG_SLUG}/members/{PARTNER_MEMBER}', json=body, headers=ah)), lambda response: member_problems(), reset_all,
     extra={'action': ['approve', 'reject', 'role', 'remove', 'block', 'unblock', 'brief', 'unbrief', 'leave'], 'role': list(ORG_ROLES) + ['Admin', 'viewer']})
fuzz('Institution Domain anlegen', ('domain', 'include_subdomains'), {'domain': 'feldprobe-medien.de'},
     lambda body: (lambda: anna.post(f'/orgs/{ORG_SLUG}/domains', json=body, headers=ah)), lambda response: domain_problems(), reset_all,
     extra={'domain': ['Uni-X.DE', '@uni-x.de', '*.uni-x.de', 'uni-x.de.', 'münchen.de', 'gmail.com', 'co.uk', 'a.b', 'x' * 64 + '.de', ' uni-x.de ', 'uni_x.de', '1.2.3.4'],
            'include_subdomains': [True, False, 'ja']})
fuzz('Institution Lizenz anfragen', ('note',), {'note': 'Wir brauchen mehr Platz fuer unsere Geraete'},
     lambda body: (lambda: anna.post(f'/orgs/{ORG_SLUG}/license', json=body, headers=ah)), lambda response: org_problems(), reset_all,
     extra={'note': ['x' * 9, 'x' * 10, 'x' * 600, 'x' * 601]})
fuzz('Institution beitreten', ('token',), {'token': ORG_TOKEN}, lambda body: (lambda: invitee.post(f'/orgs/{ORG_SLUG}/join', json=body, headers=ih)),
     lambda response: member_problems(), reset_all)
APPLICATION = {'name': 'Feldprobe Schule', 'city': 'Köln', 'street': 'Hauptstr. 1', 'contact_role': 'Lehrerin', 'kind': 'schule', 'state': 'Nordrhein-Westfalen',
               'postal_code': '50667', 'description': 'Eine Schule mit Film-AG, die Technik fuer Schulprojekte ausleihen und teilen moechte.',
               'contact_email': 'film-ag@schule-koeln.de', 'website': 'schule-koeln.de', 'email_domain': 'schule-koeln.de', 'expected_members': 10,
               'expected_items': 5, 'lending': 'internal', 'confirm': True}
fuzz('Institution bewerben', tuple(APPLICATION), APPLICATION, lambda body: (lambda: anna.post('/orgs', json=body, headers=ah)), lambda response: application_problems(), reset_all,
     extra={'name': ['Ab', 'Abc', 'x' * 80, 'x' * 81, '٣٣٣', '😀😀😀'], 'kind': list(ORG_KINDS), 'state': list(STATES), 'postal_code': ['12345', '1234', '123456', '١٢٣٤٥'],
            'contact_email': ['a@b.de', 'a@b', 'x' * 250 + '@b.de'], 'lending': list(LENDING), 'expected_members': [0, 100000, 100001, '10', 1e5],
            'expected_items': [0, 100000, 100001, '5'], 'description': ['x' * 29, 'x' * 30, 'x' * 1500, 'x' * 1501],
            'website': ['schule-koeln.de', 'https://schule-koeln.de', 'javascript:alert(1)'], 'email_domain': ['uni-x.de', 'gmail.com']})
fuzz('Fall-Notiz (Admin)', ('body', 'visibility', 'ask'), {'body': 'Telefonat mit der Schule', 'visibility': 'internal'},
     lambda body: (lambda: adm.post(f'/admin/cases/org/{ORG_ID}/notes', json=body, headers=adh)), lambda response: note_problems(), reset_all,
     extra={'body': ['x' * 2000, 'x' * 2001], 'visibility': ['internal', 'parties', 'Internal'], 'ask': [True, 'ja']})
fuzz('Bewerbung entscheiden (Admin)', ('action', 'note'), {'action': 'reject', 'note': 'Bitte zuerst die Website ergaenzen'},
     lambda body: (lambda: adm.patch(f'/admin/org-applications/{PENDING_ID}', json=body, headers=adh)), lambda response: org_problems(PENDING_ID), reset_all,
     extra={'action': ['approve_not', 'reject', 'Reject'], 'note': ['x' * 9, 'x' * 10, 'x' * 1000, 'x' * 1001, 'a\nb  c']})
fuzz('Institution sperren (Admin)', ('action', 'note', 'member_id'), {'action': 'suspend', 'note': 'Verstoss gegen die Regeln der Plattform'},
     lambda body: (lambda: adm.patch(f'/admin/orgs/{ORG_ID}', json=body, headers=adh)), lambda response: org_problems() + member_problems(), reset_all,
     extra={'action': ['suspend', 'reactivate', 'transfer_owner'], 'member_id': [PARTNER_MEMBER, str(PARTNER_MEMBER), 2 ** 40], 'note': ['x' * 9, 'x' * 10, 'x' * 1001]})
fuzz('Institution uebertragen (Admin)', ('member_id',), {'action': 'transfer_owner', 'member_id': PARTNER_MEMBER, 'note': 'Neue Leitung'},
     lambda body: (lambda: adm.patch(f'/admin/orgs/{ORG_ID}', json=body, headers=adh)), lambda response: org_problems() + member_problems(), reset_all,
     extra={'member_id': [str(PARTNER_MEMBER), PARTNER_MEMBER, 2 ** 40]})
fuzz('Lizenz entscheiden (Admin)', ('action', 'note'), {'action': 'approve', 'note': 'Freigeschaltet fuer das Semester'},
     lambda body: (lambda: adm.patch(f'/admin/org-licenses/{ORG_ID}', json=body, headers=adh)), lambda response: org_problems(), reset_all,
     extra={'action': ['approve', 'reject', 'downgrade'], 'note': ['x' * 9, 'x' * 10, 'x' * 1001]})
# ------------------------------------------------------------------ Gast-Wege: Registrierung, Passwort vergessen/zuruecksetzen, Bestaetigung erneut senden, Anmeldung, Eltern-Zustimmung -- 7.11.2026
from core.age import request_consent  # noqa: E402
from core.email_change import is_valid_email, normalize_email  # noqa: E402
from core.mail import create_verification_token  # noqa: E402
from core.passwords import password_problem  # noqa: E402
from encryption import hmac_email  # noqa: E402
from helpers import calculate_age  # noqa: E402
from models import ParentalConsent, VerificationToken  # noqa: E402

GUEST_PW = 'Kamera leihen 2027 Ruhr'
NEW_PW = 'Eine neue Passphrase 2028 Nord'
LAST = {}                                  # der Koerper des letzten Aufrufs: das Orakel prueft das Gespeicherte gegen das, was geschickt wurde
SIGNUPS = [0]
MARKS = {'user': 0, 'token': 0}


def mark_guest():
    MARKS['user'] = db.session.query(db.func.max(User.id)).scalar() or 0
    MARKS['token'] = db.session.query(db.func.max(VerificationToken.id)).scalar() or 0


def years_ago(n, days=0):
    today = date.today()
    try:
        day = today.replace(year=today.year - n)
    except ValueError:
        day = today.replace(year=today.year - n, day=28)
    return (day + timedelta(days=days)).isoformat()


def probe_user(label, confirmed=True):
    u = User(firstName='Feld', lastName=f'Gast{label}', email=f'feldprobe-gast-{label}@example.org', date_of_birth=date(1990, 5, 5), postal_code='40213',
             _password_hash=GUEST_PW, accepted_terms_at=datetime.utcnow(), accepted_disclaimer_at=datetime.utcnow(), is_over_18_confirmed=True,
             email_verified_at=datetime.utcnow() if confirmed else None)
    db.session.add(u)
    db.session.flush()
    u.password_hash = u._password_hash
    return u


with app.app_context():
    login_user, unconfirmed_user = probe_user('login'), probe_user('offen', confirmed=False)
    child = probe_user('kind')
    child.date_of_birth = date.fromisoformat(years_ago(16))
    child.is_over_18_confirmed = False
    db.session.commit()
    LOGIN_ID, LOGIN_EMAIL, OPEN_ID, OPEN_EMAIL, CHILD_ID = login_user.id, login_user.email, unconfirmed_user.id, unconfirmed_user.email, child.id
    LOGIN_HASH = db.session.get(User, LOGIN_ID)._password_hash
    mark_guest()


def signup_base():
    SIGNUPS[0] += 1
    return {'firstName': 'Probe', 'lastName': 'Person', 'email': f'feldprobe-reg-{SIGNUPS[0]}@example.org', 'password': GUEST_PW, 'date_of_birth': '1995-05-05',
            'postal_code': '40213', 'accepted_terms': True, 'accepted_disclaimer': True, 'is_over_18_confirmed': True, 'usage_purposes': 'Equipment leihen,Leute finden',
            'city': 'Düsseldorf'}


def minor_base():
    return {**signup_base(), 'date_of_birth': years_ago(16), 'is_over_18_confirmed': False, 'parent_email': f'eltern-{SIGNUPS[0]}@example.org'}


def signup_problems():
    out = []
    body = LAST['body']
    for u in User.query.filter(User.id > MARKS['user']):
        age = calculate_age(u.date_of_birth) if isinstance(u.date_of_birth, date) else None
        for key, limit in (('firstName', 60), ('lastName', 60)):
            v = getattr(u, key)
            if not isinstance(v, str) or not v.strip() or len(v) > limit or v != ' '.join(v.split()):
                out.append(f'{key}: {v!r:.40}')
        if not isinstance(u.email, str) or not is_valid_email(u.email) or u.email != normalize_email(u.email) or hmac_email(u.email) != u.email_hash:
            out.append(f'E-Mail: {u.email!r:.40}')
        if not re.fullmatch(r'[0-9]{5}', u.postal_code or '', re.ASCII):
            out.append(f'PLZ: {u.postal_code!r:.20}')
        if age is None or age < 14 or age > 120:
            out.append(f'Geburtsdatum: {u.date_of_birth!r}')
        elif age >= 18 and not u.is_over_18_confirmed:
            out.append('Erwachsen ohne Altersbestaetigung')
        elif age < 18 and not ParentalConsent.query.filter_by(user_id=u.id).first():
            out.append('Minderjaehrig ohne Eltern-Anfrage')
        if not u.accepted_terms_at or not u.accepted_disclaimer_at:
            out.append('AGB/Haftungsausschluss nicht vermerkt')
        if u.email_verified_at is not None or u.is_admin or getattr(u, 'is_super_admin', False):
            out.append('Rechte oder Bestaetigung bei der Registrierung gesetzt')
        if not isinstance(body.get('password'), str) or not u.authenticate(body['password']):
            out.append('Passwort ist nicht das gesendete')
        elif password_problem(body['password'], u.email, (u.firstName, u.lastName)):
            out.append(f'schwaches Passwort angenommen: {body["password"]!r:.30}')
        for key, limit in (('phone', 40), ('country', 60), ('state', 80), ('city', 80), ('address', 150), ('address_line_2', 100), ('profession', 100), ('bio', 2000), ('usage_purposes', 300)):
            v = getattr(u, key)
            if v is not None and (not isinstance(v, str) or len(v) > limit or (key != 'bio' and '\n' in v)):
                out.append(f'{key}: {str(v)!r:.40}')
        if u.profileImage and not is_own_image_url(u.profileImage):
            out.append('Profilbild: fremde Adresse')
        if u.referred_by is not None and (u.referred_by == u.id or db.session.get(User, u.referred_by) is None):
            out.append(f'Einladung: {u.referred_by!r}')
        if db.session.query(EquipmentOwner).filter_by(email_hash=u.email_hash).first() is not None:
            out.append('Anbieter-Konto bei der Registrierung angelegt')
    return out


def drop_guest():
    ids = [u.id for u in User.query.filter(User.id > MARKS['user'])]
    if ids:
        ParentalConsent.query.filter(ParentalConsent.user_id.in_(ids)).delete(synchronize_session=False)
        VerificationToken.query.filter(VerificationToken.user_id.in_(ids)).delete(synchronize_session=False)
        User.query.filter(User.id.in_(ids)).delete(synchronize_session=False)
    VerificationToken.query.filter(VerificationToken.id > MARKS['token']).delete(synchronize_session=False)
    mark_guest()


def via_guest(url, **kw):
    def make(body):
        LAST['body'] = body
        return lambda: guest.post(url, json=body, **kw)
    return make


SIGNUP_FIELDS = ('firstName', 'lastName', 'email', 'password', 'date_of_birth', 'postal_code', 'accepted_terms', 'accepted_disclaimer', 'is_over_18_confirmed',
                 'has_liability_insurance', 'usage_purposes', 'phone', 'country', 'state', 'city', 'address', 'address_line_2', 'profession', 'bio', 'profileImage', 'ref', 'website')
NAME_EXTRA = ['x' * 60, 'x' * 61, '  Anna   Maria  ', 'Anna\nMaria', 'a\tb', 'Ünal', '#']
fuzz('Registrierung (Erwachsene)', SIGNUP_FIELDS, signup_base, via_guest('/users'), lambda response: signup_problems(), drop_guest,
     extra={'firstName': NAME_EXTRA, 'lastName': NAME_EXTRA,
            'email': ['Probe.Mail@Example.ORG', ' feld@example.org ', 'a@b', 'a b@c.de', 'x' * 250 + '@b.de', 'ä@ü.de', 'feld@example.org​', 'ａ@example.org'],
            'password': [GUEST_PW, 'x' * 11, 'x' * 12, 'password1234', '123456789012', GUEST_PW + 'x' * 200, 'ä' * 40],
            'date_of_birth': [years_ago(14), years_ago(14, 1), years_ago(18), years_ago(18, 1), years_ago(120), years_ago(121), '0001-01-01', date.today().isoformat(),
                              '1995-5-5', '1995-05-05T00:00:00', ' 1995-05-05 '],
            'postal_code': ['40213', '4021', '402133', '٤٠٢١٣', ' 40213 ', '4021a', 'x' * 20],
            'usage_purposes': ['a' * 300, 'a' * 301, 'Equipment leihen,Sonstiges'],
            'profileImage': ['/uploads/profile/x.png', 'https://evil.example/a.png', '/uploads/../etc/passwd'],
            'ref': ['abc', '1', 'ZZZZZZ', 'a' * 100], 'country': ['Deutschland', 'x' * 60, 'x' * 61], 'bio': ['x' * 2000, 'x' * 2001, 'a\nb']})
fuzz('Registrierung (14-17 Jahre)', ('date_of_birth', 'parent_email', 'is_over_18_confirmed', 'email'), minor_base, via_guest('/users'), lambda response: signup_problems(), drop_guest,
     extra={'date_of_birth': [years_ago(14), years_ago(14, 1), years_ago(17), years_ago(18), years_ago(18, 1)],
            'parent_email': ['eltern@example.org', 'a@b', 'x' * 300, 'probe@example.org'], 'email': ['probe@example.org']})


def token_problems(purpose, user_id, address):
    """Neue Einweg-Tokens: nur fuer das Konto, dessen Adresse geschickt wurde, mit dem richtigen Zweck und der richtigen Frist."""
    out = []
    sent = normalize_email(str(LAST['body'].get('email') or '').strip()) if isinstance(LAST['body'].get('email'), str) else ''
    for t in VerificationToken.query.filter(VerificationToken.id > MARKS['token']):
        if t.purpose != purpose:
            out.append(f'Zweck: {t.purpose!r}')
        if t.user_id != user_id:
            out.append(f'Token fuer fremdes Konto: {t.user_id!r}')
        elif sent.casefold() != address.casefold():
            out.append(f'Token, obwohl die Adresse nicht passt: {sent!r:.40}')
        if t.expires_at - t.created_at > timedelta(hours=49) or t.used_at is not None:
            out.append('Frist/Status des Tokens')
    return out


fuzz('Passwort vergessen', ('email',), {'email': LOGIN_EMAIL}, via_guest('/forgot-password'), lambda response: token_problems('password_reset', LOGIN_ID, LOGIN_EMAIL), drop_guest,
     extra={'email': [LOGIN_EMAIL.upper(), f' {LOGIN_EMAIL} ', 'nobody@example.org', 'x@admin.example']})
fuzz('Bestaetigung erneut senden (Gast)', ('email',), {'email': OPEN_EMAIL}, via_guest('/resend-verification-email-public'),
     lambda response: token_problems('email_verify', OPEN_ID, OPEN_EMAIL), drop_guest, extra={'email': [OPEN_EMAIL.upper(), f' {OPEN_EMAIL} ', LOGIN_EMAIL]})
fuzz('Domain-Suche (Gast)', ('email',), {'email': 'jemand@uni-x.de'}, via_guest('/org-domains/lookup'), lambda response: [], None,
     extra={'email': ['a@b', 'x' * 300, 'jemand@UNI-X.DE ', 'a@b@c.de']})


def login_problems(response):
    body, user = LAST['body'], db.session.get(User, LOGIN_ID)
    if not isinstance(body.get('password'), str) or not user.authenticate(body['password']):
        return ['Anmeldung mit falschem Passwort angenommen']
    if not isinstance(body.get('email'), str) or normalize_email(body['email'].strip()).casefold() != LOGIN_EMAIL.casefold():
        return [f'Anmeldung mit fremder Adresse angenommen: {body.get("email")!r:.40}']
    return []


fuzz('Anmeldung', ('email', 'password'), {'email': LOGIN_EMAIL, 'password': GUEST_PW}, via_guest('/login'), login_problems, None,
     extra={'email': [LOGIN_EMAIL.upper(), f' {LOGIN_EMAIL} ', LOGIN_EMAIL + '​'], 'password': [GUEST_PW + ' ', GUEST_PW.upper()]})


def reset_base():
    with app.app_context():
        vt = create_verification_token(user_id=LOGIN_ID, purpose='password_reset', target_value=LOGIN_EMAIL, ttl_hours=2)
        RESET['token'] = vt.raw_token
    return {'new_password': NEW_PW}


RESET = {}


def reset_call(body):
    LAST['body'] = body
    return lambda: guest.post(f'/reset-password/{RESET["token"]}', json=body)


def reset_problems(response):
    pw, user = LAST['body'].get('new_password'), db.session.get(User, LOGIN_ID)
    if not isinstance(pw, str) or not user.authenticate(pw):
        return ['Passwort ist nicht das gesendete']
    problem = password_problem(pw, user.email, (user.firstName, user.lastName))
    return [f'schwaches Passwort angenommen: {pw!r:.30}'] if problem else []


def reset_back():
    u = db.session.get(User, LOGIN_ID)
    u._password_hash, u.sessions_valid_after = LOGIN_HASH, None
    drop_guest()


fuzz('Passwort zuruecksetzen', ('new_password',), reset_base, reset_call, reset_problems, reset_back,
     extra={'new_password': [NEW_PW, 'x' * 11, 'x' * 12, 'password1234', NEW_PW + 'x' * 200, LOGIN_EMAIL.split('@')[0]]})


def consent_base():
    with app.app_context():
        db.session.query(ParentalConsent).filter_by(user_id=CHILD_ID).delete()
        _, token = request_consent(db.session.get(User, CHILD_ID), 'eltern@example.org', 'account')
        db.session.commit()
        RESET['consent'] = token
    return {'decision': 'confirm', 'accept_liability': True}


def consent_call(body):
    LAST['body'] = body
    return lambda: guest.post(f'/parental-consent/{RESET["consent"]}', json=body)


def consent_problems(response):
    row = ParentalConsent.query.filter_by(user_id=CHILD_ID).order_by(ParentalConsent.id.desc()).first()
    child = db.session.get(User, CHILD_ID)
    if row.status not in ('confirmed', 'declined'):
        return [f'Status: {row.status!r}']
    if row.status == 'confirmed' and (not row.liability_accepted or not child.parental_consent_at):
        return ['Zustimmung ohne Haftungshinweis oder ohne Vermerk am Kind']
    if row.status == 'declined' and child.parental_consent_at:
        return ['Abgelehnt, aber am Kind als zugestimmt vermerkt']
    return []


def consent_back():
    db.session.query(ParentalConsent).filter_by(user_id=CHILD_ID).delete()
    db.session.get(User, CHILD_ID).parental_consent_at = None


fuzz('Eltern-Zustimmung', ('decision', 'accept_liability'), consent_base, consent_call, consent_problems, consent_back,
     extra={'decision': ['confirm', 'decline', 'Confirm'], 'accept_liability': [True, False, 'ja', 1]})

# ------------------------------------------------------------------ Web-Push: Abo speichern und loeschen (21.11.2026)
import os as _os  # noqa: E402
from core import push as _push  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec as _ec  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding as _Enc, PublicFormat as _Fmt  # noqa: E402
from models import PushSubscription  # noqa: E402

_os.environ['VAPID_PRIVATE_KEY'] = _push.generate_private_key()


def push_base():
    pk = _ec.generate_private_key(_ec.SECP256R1())
    return {'endpoint': f'https://fcm.googleapis.com/fcm/send/probe-{_os.urandom(4).hex()}',
            'keys': {'p256dh': _push.b64e(pk.public_key().public_bytes(_Enc.X962, _Fmt.UncompressedPoint)), 'auth': _push.b64e(_os.urandom(16))}}


def push_problems(response):
    """Jeder gespeicherte Eintrag muss ein gueltiges Abo sein (erlaubte Adresse, Punkt auf der Kurve, auth 16 Byte); die Antwort nennt nie den Endpunkt."""
    out = []
    for row in PushSubscription.query.filter_by(account_type='user', account_id=ANNA).all():
        try:
            _push.clean_subscription({'endpoint': row.endpoint, 'keys': {'p256dh': row.p256dh, 'auth': row.auth}})
        except ValueError as exc:
            out.append(f'gespeichert, aber ungueltig: {exc}')
    if 'endpoint' in response.get_data(as_text=True):
        out.append('Antwort nennt den Endpunkt')
    return out[:1]


def push_back():
    PushSubscription.query.delete()


fuzz('Web-Push-Abo', ('endpoint', 'keys.p256dh', 'keys.auth'), push_base, lambda body: (lambda: anna.post('/push/subscriptions', json=body, headers=ah)),
     push_problems, push_back,
     extra={'endpoint': ['https://updates.push.services.mozilla.com/wpush/v2/abc', 'https://web.push.apple.com/Qabc',
                         'https://wns2-par02p.notify.windows.com/w/?token=x', 'https://fcm.googleapis.com/fcm/send/ok']})


def push_del_base():
    with app.app_context():
        PushSubscription.query.delete()
        db.session.commit()
    mine, foreign = push_base(), push_base()
    anna.post('/push/subscriptions', json=mine, headers=ah)
    invitee.post('/push/subscriptions', json=foreign, headers=ih)
    return {'endpoint': mine['endpoint']}


def push_del_problems(response):
    """Loeschen betrifft nur das eigene Konto: das Geraet der anderen Person bleibt."""
    if PushSubscription.query.filter_by(account_type='user', account_id=INVITEE).count() != 1:
        return ['Geraet einer anderen Person geloescht']
    return []


fuzz('Web-Push-Abo loeschen', ('endpoint', 'id', 'all'), push_del_base, lambda body: (lambda: anna.delete('/push/subscriptions', json=body, headers=ah)),
     push_del_problems, push_back)

# ------------------------------------------------------------------ Admin-Wege (22.11.2026, I38): bisher nur Institutions-Faelle -- jetzt alle Schreib-Wege der Moderation
import math  # noqa: E402
from sqlalchemy import inspect as sa_inspect  # noqa: E402
from core.collaborators import canonical_key  # noqa: E402
from core.inputs import record_id  # noqa: E402
from core.listing_fields import MAX_PURCHASE_EUR  # noqa: E402
from core.verification import VALID_YEARS  # noqa: E402
from models import (AccountTotp, AdminAuditLog, AdminCase, Announcement, DamageClaim, EquipmentDamage, FeaturedEquipment,  # noqa: E402
                    IdentityVerification, OwnerInbox, SystemNotification, UserInbox)
from routes.announcements import LINK_RE  # noqa: E402

sup, sh = client('admin', ADMIN_ID, True)   # Super-Admin: Admin-Recht vergeben, Zwei-Faktor zuruecksetzen
LAST = {}   # zuletzt gesendeter Inhalt: manche Orakel muessen wissen, WAS geschickt wurde (z. B. ob eine Nummer eine echte Zahl war)


def rec(make_call):
    def wrapped(body):
        call = make_call(body)

        def run():
            LAST['body'] = body
            return call()
        return run
    return wrapped


def row_snap(row):
    """Alle Spalten einer Zeile merken (Modell, Nummer, Werte) -- row_back stellt sie wieder her, auch wenn die Zeile geloescht wurde."""
    return type(row), row.id, {a.key: getattr(row, a.key) for a in sa_inspect(type(row)).column_attrs}


def row_back(snap):
    model, pk, values = snap
    row = db.session.get(model, pk)
    if row is None:
        db.session.add(model(**values))
    else:
        for key, value in values.items():
            setattr(row, key, value)


ADM_TABLES = (AdminAuditLog, SystemNotification, CaseNote)
ADM_MARK, ADM_CASES = {}, []


def adm_mark():
    for model in ADM_TABLES:
        ADM_MARK[model] = db.session.query(db.func.max(model.id)).scalar() or 0
    ADM_CASES[:] = [row_snap(r) for r in AdminCase.query.all()]


def adm_clean():
    """Raeumt weg, was JEDE Admin-Handlung nebenbei schreibt: Protokoll, Glocken, Fall-Verlauf, Zustaendigkeit."""
    for model in ADM_TABLES:
        model.query.filter(model.id > ADM_MARK[model]).delete()
    keep = {snap[1] for snap in ADM_CASES}
    for row in AdminCase.query.all():
        if row.id not in keep:
            db.session.delete(row)
    for snap in ADM_CASES:
        row_back(snap)


def side_problems():
    """Was jede Admin-Handlung nebenbei schreibt: Protokoll-Eintrag (gueltiges JSON, nicht riesig) und Glocken (Text nicht riesig)."""
    for a in AdminAuditLog.query.filter(AdminAuditLog.id > ADM_MARK[AdminAuditLog]):
        if a.details is not None:
            if len(a.details) > 5000:
                return [f'Protokoll {a.action}: {len(a.details)} Zeichen']
            try:
                json.loads(a.details)
            except ValueError:
                return [f'Protokoll {a.action}: kein JSON']
        if a.target_id is not None and (not isinstance(a.target_id, int) or isinstance(a.target_id, bool)):
            return [f'Protokoll {a.action}: Ziel {a.target_id!r}']
    for n in SystemNotification.query.filter(SystemNotification.id > ADM_MARK[SystemNotification]):
        if len(n.title or '') > 200 or len(n.body or '') > 4000:
            return [f'Glocke "{(n.title or "")[:30]}": {len(n.body or "")} Zeichen']
    return []


def id_problem(value, label):
    """Eine Nummer muss eine echte ganze Zahl sein (oder Text aus Ziffern, wie bei record_id) -- true/Liste/Bruch darf nicht wie 1 wirken."""
    return [] if record_id(value) is not None else [f'{label} akzeptiert: {value!r:.30}']


def long_text(value, limit):
    return value is not None and (not isinstance(value, str) or len(value) > limit)


# Ausgangszeilen (direkt in der Datenbank, ohne Glocken/Protokoll)
with app.app_context():
    PARTNER_ROW = db.session.get(User, PARTNER)
    PARTNER_ROW.bio = PARTNER_ROW.bio or 'Ich drehe Kurzfilme'
    ann = Announcement(text='Wartung am Samstag', level='info', starts_at=datetime.utcnow(), ends_at=datetime.utcnow() + timedelta(days=2), created_by=ADMIN_ID)
    com = Equipment(**{**{a.key: getattr(db.session.get(Equipment, EQ_ID), a.key) for a in sa_inspect(Equipment).column_attrs if a.key != 'id'},
                       'name': 'Feldprobe Community-Ort', 'listing_type': 'location', 'community_status': 'pending', 'is_community_owned': False,
                       'community_request': json.dumps({'permit_rules': 'Betreten erlaubt, kein Stativ', 'sources': 'https://stadt.example/park',
                                                        'requested_at': datetime.utcnow().isoformat() + 'Z'})})
    fb = FeedbackSubmission(user_id=ANNA, category='other', message='Probe: Fehler auf der Startseite', status='open')
    rep = Report(reporter_id=ANNA, reporter_type='user', report_type='person', reported_user_id=PARTNER, category='harassment',
                 description='Hat mich beleidigt', status='pending')
    dec = Report(reporter_id=ANNA, reporter_type='user', report_type='content', content_kind='direct', content_id=FOREIGN_MSG, reported_user_id=PARTNER,
                 category='harassment', description='Beleidigung', status='pending', evidence='{}', evidence_window=5)
    claim = DamageClaim(agreement_id=AG, reported_by='owner', description='Kratzer am Gehaeuse', amount_claimed_cents=5000, status='reported')
    ver = IdentityVerification(person_type='user', person_id=PARTNER, method='in_person', status='verified', name_matches=True, note='vor Ort gesehen',
                               expires_at=datetime.utcnow() + timedelta(days=365))
    totp = AccountTotp(account_type='user', account_id=INVITEE, secret='JBSWY3DPEHPK3PXP', enabled_at=datetime.utcnow(), failed_count=0)
    db.session.add_all([ann, com, fb, rep, dec, claim, ver, totp])
    db.session.commit()
    ANN_ID, COM_ID, FB_ID, RP_ID, DEC_ID, CL_ID, VER_ID = ann.id, com.id, fb.id, rep.id, dec.id, claim.id, ver.id
    SNAP = {name: row_snap(row) for name, row in (('ann', ann), ('com', com), ('fb', fb), ('rep', rep), ('claim', claim), ('ver', ver), ('partner', PARTNER_ROW),
                                                  ('msg', db.session.get(Message, FOREIGN_MSG)), ('ag', db.session.get(RentalAgreement, AG)),
                                                  ('eq', db.session.get(Equipment, EQ_ID)), ('invitee', db.session.get(User, INVITEE)),
                                                  ('owner', db.session.get(EquipmentOwner, OTHER_OWNER)), ('dec', dec))}
    SNAP['status'] = [row_snap(s) for s in EquipmentStatus.query.filter_by(equipment_id=EQ_ID)]
    SNAP['totp'] = [row_snap(t) for t in AccountTotp.query.all()]
    # Konten, die ein Zwei-Faktor-Zuruecksetzen treffen kann (auch Nr. 1 = die Admin selbst: ihre Sitzung endet dabei -- ohne Zurueckstellen waeren alle Folge-Aufrufe 401)
    SNAP['persons'] = [row_snap(person_row(k, i)) for k, i in sorted({key for pid in (ADMIN_ID, ANNA, INVITEE, PARTNER, 1) for key in person_keys('user', pid)})]
    MARKS = {m: db.session.query(db.func.max(m.id)).scalar() or 0 for m in (Thread, FeaturedEquipment, Announcement, IdentityVerification, EquipmentDamage)}
    adm_mark()

# ---- Feedback bearbeiten
def feedback_back():
    row_back(SNAP['fb'])
    adm_clean()


def feedback_oracle(response):
    f = db.session.get(FeedbackSubmission, FB_ID)
    out = []
    if long_text(f.admin_notes, 5000):
        out.append(f'Notiz: {type(f.admin_notes).__name__}, {len(str(f.admin_notes))} Zeichen')
    if f.status not in ('open', 'resolved'):
        out.append(f'Status: {f.status!r}')
    if (f.status == 'resolved') != (f.resolved_at is not None):
        out.append(f'Status {f.status} mit Erledigt-Zeit {f.resolved_at}')
    return out + side_problems()


fuzz('Feedback bearbeiten (Admin)', ('status', 'admin_notes'), {'status': 'resolved', 'admin_notes': 'Erledigt, danke'},
     lambda body: (lambda: adm.patch(f'/admin/feedback/{FB_ID}', json=body, headers=adh)), feedback_oracle, feedback_back,
     extra={'status': ['open', 'resolved', 'Resolved'], 'admin_notes': ['x' * 5000, 'x' * 5001] + LONG_TEXT})


# ---- Meldung bearbeiten / wieder oeffnen
def report_back():
    row_back(SNAP['rep'])
    adm_clean()


def report_resolved_back():
    model, pk, values = SNAP['rep']
    row_back((model, pk, {**values, 'status': 'resolved', 'resolved_by': ADMIN_ID, 'resolved_at': datetime.utcnow()}))
    adm_clean()


def report_oracle(response):
    r = db.session.get(Report, RP_ID)
    out = []
    if long_text(r.admin_notes, 5000):
        out.append(f'Notiz: {type(r.admin_notes).__name__}, {len(str(r.admin_notes))} Zeichen')
    if r.status not in ('pending', 'investigating', 'resolved', 'dismissed'):
        out.append(f'Status: {r.status!r}')
    if r.status in ('resolved', 'dismissed') and (r.resolved_by != ADMIN_ID or r.resolved_at is None):
        out.append('entschieden ohne Bearbeiter oder Zeit')
    if r.status in ('pending', 'investigating') and (r.resolved_by is not None or r.resolved_at is not None):
        out.append(f'wieder offen ({r.status}), aber "entschieden von/am" steht noch da')
    return out + side_problems()


fuzz('Meldung bearbeiten (Admin)', ('status', 'reason', 'admin_notes'), {'status': 'resolved', 'reason': 'Verwarnung erteilt'},
     lambda body: (lambda: adm.patch(f'/admin/report/{RP_ID}', json=body, headers=adh)), report_oracle, report_back,
     extra={'status': ['pending', 'investigating', 'resolved', 'dismissed', 'Resolved'], 'reason': ['x' * 1000, 'x' * 1001] + LONG_TEXT,
            'admin_notes': ['x' * 5000, 'x' * 5001] + LONG_TEXT})
with app.app_context():
    report_resolved_back()
    db.session.commit()
fuzz('Meldung wieder oeffnen (Admin)', ('status',), {'status': 'pending'},
     lambda body: (lambda: adm.patch(f'/admin/report/{RP_ID}', json=body, headers=adh)), report_oracle, report_resolved_back,
     extra={'status': ['pending', 'investigating', 'resolved', 'dismissed']})
with app.app_context():
    report_back()
    db.session.commit()


# ---- Entscheidung ueber eine Inhalts-Meldung
def decide_back():
    row_back(SNAP['dec'])
    row_back(SNAP['msg'])
    adm_clean()


def decide_oracle(response):
    r, m = db.session.get(Report, DEC_ID), db.session.get(Message, FOREIGN_MSG)
    out = []
    if r.decision not in ('no_violation', 'content_removed', 'warning'):
        out.append(f'Entscheidung: {r.decision!r}')
    if long_text(r.decision_reason, 2000):
        out.append(f'Begruendung: {type(r.decision_reason).__name__}, {len(str(r.decision_reason))} Zeichen')
    if r.decision != 'no_violation' and not (r.decision_reason or '').strip():
        out.append('Massnahme ohne Begruendung')
    if (r.decision == 'content_removed') != (m.removed_by_moderation_at is not None):
        out.append('Zustand des Beitrags passt nicht zur Entscheidung')
    if r.status != ('dismissed' if r.decision == 'no_violation' else 'resolved'):
        out.append(f'Status {r.status} zur Entscheidung {r.decision}')
    return out + side_problems()


fuzz('Inhalt entscheiden (Admin)', ('decision', 'reason'), {'decision': 'warning', 'reason': 'Beleidigung im Chat'},
     lambda body: (lambda: adm.post(f'/admin/report/{DEC_ID}/decide', json=body, headers=adh)), decide_oracle, decide_back,
     extra={'decision': ['no_violation', 'content_removed', 'warning'], 'reason': ['x' * 2000, 'x' * 2001] + LONG_TEXT})


# ---- Moderation: Projekt verbergen, Profiltext entfernen -- darf NUR das gemeinte Ding anfassen
def moderation_state():
    return ({p.id: (p.is_published, p.moderation_hidden_at, p.moderation_reason) for p in Project.query.all()},
            {u.id: (u.bio, u.profileImage) for u in User.query.all()},
            {o.id: (o.bio, o.profileImage) for o in EquipmentOwner.query.all()},
            {e.id: (e.moderation_hidden_at, e.moderation_reason) for e in Equipment.query.all()},
            {r.id: (r.status, r.resolved_by, r.decision) for r in Report.query.all()})


with app.app_context():
    MOD_BEFORE = moderation_state()


def moderate_back():
    before = MOD_BEFORE
    for p in Project.query.all():
        if p.id in before[0]:
            p.is_published, p.moderation_hidden_at, p.moderation_reason = before[0][p.id]
    for u in User.query.all():
        if u.id in before[1]:
            u.bio, u.profileImage = before[1][u.id]
    for o in EquipmentOwner.query.all():
        if o.id in before[2]:
            o.bio, o.profileImage = before[2][o.id]
    for e in Equipment.query.all():
        if e.id in before[3]:
            e.moderation_hidden_at, e.moderation_reason = before[3][e.id]
    for r in Report.query.all():
        if r.id in before[4]:
            r.status, r.resolved_by, r.decision = before[4][r.id]
    adm_clean()


def moderate_oracle(response):
    body = LAST['body']
    names = ('Projekt', 'Nutzer:in', 'Anbieter:in', 'Anzeige', 'Meldung')
    allowed = {n: set() for n in names}
    oid, rid = record_id(body.get('id')), record_id(body.get('report_id'))
    if oid is not None:
        if body.get('kind') == 'project':
            allowed['Projekt'].add(oid)
        elif body.get('kind') == 'person':
            allowed['Nutzer:in' if body.get('person_type') == 'user' else 'Anbieter:in'].add(oid)
        elif body.get('kind') == 'equipment':
            allowed['Anzeige'].add(oid)
    if rid is not None:
        allowed['Meldung'].add(rid)
    out = []
    if body.get('id') is not None:
        out += id_problem(body.get('id'), 'Nummer id')
    if body.get('report_id'):
        out += id_problem(body.get('report_id'), 'Nummer report_id')
    for name, before, after in zip(names, MOD_BEFORE, moderation_state()):
        changed = {k for k in after if before.get(k) != after[k]} - allowed[name]
        if changed:
            out.append(f'{name} veraendert, das nicht gemeint war: {sorted(changed)[:3]}')
    return out + side_problems()


fuzz('Moderation Projekt (Admin)', ('kind', 'action', 'id', 'reason', 'report_id'), {'kind': 'project', 'action': 'hide', 'id': PID, 'reason': 'Verstoss gegen die Regeln'},
     rec(lambda body: (lambda: adm.post('/admin/moderate', json=body, headers=adh))), moderate_oracle, moderate_back,
     extra={'kind': ['project', 'review', 'place_review', 'person', 'equipment'], 'action': ['hide', 'unhide', 'remove', 'clear_bio'], 'id': [str(PID), PID, 1, ANNA],
            'reason': ['x' * 1000, 'x' * 1001] + LONG_TEXT, 'report_id': [RP_ID, str(RP_ID), DEC_ID]})
fuzz('Moderation Person (Admin)', ('action', 'id', 'person_type', 'reason'),
     {'kind': 'person', 'action': 'clear_bio', 'id': PARTNER, 'person_type': 'user', 'reason': 'Beleidigender Text im Profil'},
     rec(lambda body: (lambda: adm.post('/admin/moderate', json=body, headers=adh))), moderate_oracle, moderate_back,
     extra={'action': ['clear_image', 'clear_bio', 'hide'], 'id': [str(PARTNER), PARTNER, 1, ANNA], 'person_type': ['user', 'owner', 'admin'], 'reason': ['x' * 1000, 'x' * 1001]})


# ---- Nachricht der Moderation an eine Person
def adminmsg_back():
    tids = [t.id for t in Thread.query.filter(Thread.id > MARKS[Thread])]
    if tids:
        for model in (Message, ThreadParticipant, UserInbox, OwnerInbox):
            model.query.filter(model.thread_id.in_(tids)).delete(synchronize_session=False)
        Thread.query.filter(Thread.id.in_(tids)).delete(synchronize_session=False)
    adm_clean()


def adminmsg_oracle(response):
    tid = response.json.get('thread_id') if isinstance(response.json, dict) else None
    msg = Message.query.filter_by(thread_id=tid).order_by(Message.id.desc()).first() if isinstance(tid, int) else None
    if msg is None:
        return [f'Antwort ohne Nachricht (thread_id {tid!r})']
    out = id_problem(LAST['body'].get('recipient_id'), 'Empfaenger-Nummer')
    if not isinstance(msg.content, str) or not msg.content.strip() or len(msg.content) > 5000:
        out.append(f'Inhalt: {type(msg.content).__name__}, {len(str(msg.content))} Zeichen')
    thread = db.session.get(Thread, tid)
    if long_text(thread.subject, 200):
        out.append(f'Betreff: {type(thread.subject).__name__}, {len(str(thread.subject))} Zeichen')
    for p in ThreadParticipant.query.filter_by(thread_id=tid):
        if (p.participant_type, p.participant_id) != ('admin', ADMIN_ID):
            reason = unreachable('owner' if p.participant_type == 'owner' else 'user', p.participant_id)
            if reason:
                out.append(f'Nachricht an: {reason}')
    return out + side_problems()


fuzz('Admin-Nachricht', ('recipient_id', 'recipient_type', 'subject', 'content'),
     {'recipient_id': INVITEE, 'recipient_type': 'user', 'subject': 'Hinweis zu deiner Anzeige', 'content': 'Bitte ergaenze die Adresse.'},
     rec(lambda body: (lambda: adm.post('/admin/message', json=body, headers=adh))), adminmsg_oracle, adminmsg_back,
     extra={'recipient_id': [str(INVITEE), INVITEE, ANNA, OTHER_OWNER] + GONE + UNCONFIRMED, 'recipient_type': ['user', 'owner', 'admin'],
            'subject': ['x' * 200, 'x' * 201] + LONG_TEXT, 'content': ['x' * 5000, 'x' * 5001] + LONG_TEXT})


# ---- Sperren und Einschraenkungen (Nutzer:in und Anbieter:in)
def restriction_oracle(model, pid):
    def oracle(response):
        acc = db.session.get(model, pid)
        now = datetime.utcnow()
        out = []
        for prefix, label in (('account_locked', 'Sperre'), ('activity_restricted', 'Einschraenkung')):
            flag, until, why = getattr(acc, 'is_' + prefix), getattr(acc, prefix + '_until'), getattr(acc, prefix + '_reason')
            if flag and until is not None and not now < until <= now + timedelta(days=366):
                out.append(f'{label}: Ende {until}')
            if long_text(why, 1000):
                out.append(f'{label}-Grund: {type(why).__name__}, {len(str(why))} Zeichen')
            if not flag and (until is not None or why is not None):
                out.append(f'{label} aus, aber Ende oder Grund noch gesetzt')
        if isinstance(LAST['body'].get('duration_days'), bool):
            out.append('Dauer true/false akzeptiert')
        return out + side_problems()
    return oracle


RESTRICT_BASE = {'type': 'activity', 'action': 'apply', 'duration_days': 3, 'reason': 'Mehrfach gegen die Regeln verstossen'}
RESTRICT_EXTRA = {'type': ['lock', 'activity'], 'action': ['apply', 'lift'], 'duration_days': [1, 365, 366, '7', ' 7', 7.5, 1000, '1e2'],
                  'reason': ['x' * 1000, 'x' * 1001] + LONG_TEXT}
fuzz('Nutzer:in sperren (Admin)', ('type', 'action', 'duration_days', 'reason'), RESTRICT_BASE,
     rec(lambda body: (lambda: adm.patch(f'/admin/user/{INVITEE}/restriction', json=body, headers=adh))), restriction_oracle(User, INVITEE),
     lambda: (row_back(SNAP['invitee']), adm_clean()), extra=RESTRICT_EXTRA)
fuzz('Anbieter:in sperren (Admin)', ('type', 'action', 'duration_days', 'reason'), RESTRICT_BASE,
     rec(lambda body: (lambda: adm.patch(f'/admin/owner/{OTHER_OWNER}/restriction', json=body, headers=adh))), restriction_oracle(EquipmentOwner, OTHER_OWNER),
     lambda: (row_back(SNAP['owner']), adm_clean()), extra=RESTRICT_EXTRA)


# ---- Schadensfall entscheiden
def claim_back():
    for key in ('claim', 'ag'):
        row_back(SNAP[key])
    for snap in SNAP['status']:
        row_back(snap)
    EquipmentDamage.query.filter(EquipmentDamage.id > MARKS[EquipmentDamage]).delete()
    adm_clean()


def claim_oracle(response):
    c, ag = db.session.get(DamageClaim, CL_ID), db.session.get(RentalAgreement, AG)
    out = []
    if c.status not in ('under_review', 'settled', 'confirmed', 'dismissed', 'resolved_deposit', 'resolved_insurer'):
        out.append(f'Status: {c.status!r}')
    if c.status != 'under_review' and (not isinstance(c.resolution_notes, str) or not 10 <= len(c.resolution_notes) <= 1500):
        out.append(f'Begruendung: {type(c.resolution_notes).__name__}, {len(str(c.resolution_notes))} Zeichen')
    cents = c.deposit_amount_applied_cents
    if cents is not None and (not isinstance(cents, int) or cents < 0 or cents > max(ag.deposit_amount_cents or 0, 0)):
        out.append(f'Kaution angerechnet: {cents!r} bei Kaution {ag.deposit_amount_cents!r}')
    return out + side_problems()


fuzz('Schadensfall entscheiden (Admin)', ('status', 'resolution_notes', 'deposit_amount_applied_cents'),
     {'status': 'confirmed', 'resolution_notes': 'Schaden bestaetigt, Kratzer am Gehaeuse', 'deposit_amount_applied_cents': 0},
     lambda body: (lambda: adm.patch(f'/admin/damage_claims/{CL_ID}', json=body, headers=adh)), claim_oracle, claim_back,
     extra={'status': ['under_review', 'settled', 'confirmed', 'dismissed', 'resolved_deposit', 'resolved_insurer'],
            'resolution_notes': ['x' * 9, 'x' * 10, 'x' * 1500, 'x' * 1501] + LONG_TEXT, 'deposit_amount_applied_cents': [100, 10 ** 7, 10 ** 12, '500', 1e3]})


# ---- Wert einer Anzeige pruefen
def equipment_value_oracle(response):
    e = db.session.get(Equipment, EQ_ID)
    body = LAST['body']
    out = []
    v = e.estimated_value
    if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0 <= v <= MAX_PURCHASE_EUR):
        out.append(f'Wert: {v!r}')
    if e.value_tier is not None and (isinstance(e.value_tier, bool) or e.value_tier not in (1, 2, 3, 4)):
        out.append(f'Stufe: {e.value_tier!r}')
    if e.value_status not in ('auto_approved', 'needs_review', 'manual_required', None):
        out.append(f'Wert-Status: {e.value_status!r}')
    if isinstance(body.get('value_tier'), bool):
        out.append('Stufe true/false akzeptiert')
    return out + side_problems()


fuzz('Anzeige-Wert (Admin)', ('estimated_value', 'value_tier', 'value_status'), {'estimated_value': 800, 'value_tier': 2, 'value_status': 'auto_approved'},
     rec(lambda body: (lambda: adm.patch(f'/admin/equipment/{EQ_ID}', json=body, headers=adh))), equipment_value_oracle,
     lambda: (row_back(SNAP['eq']), adm_clean()),
     extra={'estimated_value': [0, MAX_PURCHASE_EUR, MAX_PURCHASE_EUR + 1, '1234.5', '1,5'], 'value_tier': [1, 2, 3, 4, 5, 0],
            'value_status': ['auto_approved', 'needs_review', 'manual_required']})

CUR = {}


def doomed_base():
    with app.app_context():
        src = db.session.get(Equipment, EQ_ID)
        copy = Equipment(**{**{a.key: getattr(src, a.key) for a in sa_inspect(Equipment).column_attrs if a.key != 'id'}, 'name': 'Feldprobe Admin-Loeschen'})
        db.session.add(copy)
        db.session.commit()
        CUR['eq'] = copy.id
    return {'reason': 'Verstoss gegen die Regeln der Plattform'}


def doomed_back():
    for e in Equipment.query.filter_by(name='Feldprobe Admin-Loeschen'):
        db.session.delete(e)
    adm_clean()


def doomed_oracle(response):
    e = db.session.get(Equipment, CUR['eq'])
    out = []
    if e is not None and e.is_active:
        out.append('Anzeige nach dem Entfernen noch aktiv')
    if e is not None and long_text(e.moderation_reason, 1000):
        out.append(f'Grund: {type(e.moderation_reason).__name__}, {len(str(e.moderation_reason))} Zeichen')
    return out + side_problems()


fuzz('Anzeige entfernen (Admin)', ('reason',), doomed_base, lambda body: (lambda: adm.delete(f'/admin/equipment/{CUR["eq"]}', json=body, headers=adh)),
     doomed_oracle, doomed_back, extra={'reason': ['x' * 9, 'x' * 10, 'x' * 1000, 'x' * 1001] + LONG_TEXT})


# ---- Tipp der Woche
def tip_back():
    FeaturedEquipment.query.filter(FeaturedEquipment.id > MARKS[FeaturedEquipment]).delete()
    adm_clean()


def tip_oracle(response):
    out = []
    for t in FeaturedEquipment.query.filter(FeaturedEquipment.id > MARKS[FeaturedEquipment]):
        span = (t.ends_at - t.starts_at).total_seconds() / 86400
        if not 0.99 <= span <= 31.01:
            out.append(f'Tipp-Dauer: {span:.0f} Tage')
        if isinstance(LAST['body'].get('days'), bool) and span < 1.01:
            out.append('Tage true/false zaehlt als 1 Tag')
        if t.note is not None and (not isinstance(t.note, str) or not t.note or len(t.note) > 200):
            out.append(f'Tipp-Text: {type(t.note).__name__}, {len(str(t.note))} Zeichen')
    return out + side_problems()


fuzz('Tipp der Woche (Admin)', ('note', 'days'), {'note': 'Schoenes Set', 'days': 7},
     rec(lambda body: (lambda: adm.post(f'/admin/equipment/{EQ_ID}/tip', json=body, headers=adh))), tip_oracle, tip_back,
     extra={'note': ['x' * 200, 'x' * 201] + LONG_TEXT, 'days': [1, 31, 32, '7', 7.5, 1000]})


# ---- Ankuendigung anlegen / beenden
def announce_back():
    Announcement.query.filter(Announcement.id > MARKS[Announcement]).delete()
    row_back(SNAP['ann'])
    adm_clean()


def announce_oracle(response):
    out = []
    for a in Announcement.query.filter(Announcement.id > MARKS[Announcement]):
        if not isinstance(a.text, str) or not 5 <= len(a.text) <= 300 or a.text != ' '.join(a.text.split()):
            out.append(f'Text: {type(a.text).__name__}, {len(str(a.text))} Zeichen')
        if a.level not in ('info', 'warning'):
            out.append(f'Stufe: {a.level!r}')
        if a.link is not None and not LINK_RE.match(a.link):
            out.append(f'Link: {a.link!r:.40}')
        span = (a.ends_at - a.starts_at).total_seconds() / 86400
        if not 0.99 <= span <= 30.01:
            out.append(f'Dauer: {span:.0f} Tage')
    if isinstance(LAST['body'].get('days'), bool):
        out.append('Dauer true/false akzeptiert')
    return out + side_problems()


fuzz('Ankuendigung anlegen (Admin)', ('text', 'level', 'link', 'days'), {'text': 'Wartung am Samstag von 2 bis 3 Uhr', 'level': 'info', 'link': '/hilfe', 'days': 3},
     rec(lambda body: (lambda: adm.post('/admin/announcements', json=body, headers=adh))), announce_oracle, announce_back,
     extra={'text': ['x' * 4, 'x' * 5, 'x' * 300, 'x' * 301, '  viele   Leerzeichen  hier '], 'level': ['info', 'warning', 'error'],
            'link': ['/hilfe', 'https://crewkit.example/x', '//evil.example', '/\\evil.example', 'http://x.de', 'javascript:alert(1)', '/' + 'x' * 301],
            'days': [1, 30, 31, '5', 2.5]})
fuzz('Ankuendigung beenden (Admin)', ('action',), {'action': 'end'}, lambda body: (lambda: adm.patch(f'/admin/announcements/{ANN_ID}', json=body, headers=adh)),
     lambda response: side_problems(), announce_back, extra={'action': ['end', 'End']})


# ---- Ausweis bestaetigen / widerrufen
def verify_back():
    IdentityVerification.query.filter(IdentityVerification.id > MARKS[IdentityVerification]).delete()
    row_back(SNAP['partner'])
    adm_clean()


def verify_oracle(response):
    body = LAST['body']
    person = body.get('person') if isinstance(body.get('person'), dict) else {}
    out = id_problem(person.get('id'), 'Nummer')
    if person.get('type') not in ('user', 'owner'):
        out.append(f'Art akzeptiert: {person.get("type")!r}')
    now = datetime.utcnow()
    rows = IdentityVerification.query.filter(IdentityVerification.id > MARKS[IdentityVerification]).all()
    if not rows:
        out.append('Antwort 2xx, aber keine Pruefung gespeichert')
    for r in rows:
        if not now < r.expires_at <= now + timedelta(days=365 * VALID_YEARS + 1):
            out.append(f'Ablauf: {r.expires_at}')
        if r.verified_birth_date is not None and not date(1900, 1, 1) <= r.verified_birth_date <= date.today():
            out.append(f'Geburtsdatum: {r.verified_birth_date}')
        if long_text(r.note, 200):
            out.append(f'Notiz: {type(r.note).__name__}, {len(str(r.note))} Zeichen')
    dob = db.session.get(User, PARTNER).date_of_birth
    if dob is not None and not date(1900, 1, 1) <= dob <= date.today():
        out.append(f'Geburtsdatum im Konto: {dob}')
    if 'name_matches' in body and not isinstance(body['name_matches'], bool):
        out.append(f'name_matches als {body["name_matches"]!r} akzeptiert')
    return out + side_problems()


VERIFY_BASE = {'person': {'type': 'user', 'id': PARTNER}, 'method': 'in_person', 'document_valid_until': '2031-01-01', 'birth_date': '1990-05-17',
               'name_matches': True, 'note': 'Ausweis vor Ort gesehen'}
fuzz('Ausweis bestaetigen (Admin)', ('person.type', 'person.id', 'method', 'document_valid_until', 'birth_date', 'name_matches', 'note'), VERIFY_BASE,
     rec(lambda body: (lambda: adm.post('/admin/verification', json=body, headers=adh))), verify_oracle, verify_back,
     extra={'person.id': [str(PARTNER), PARTNER, ANNA, 1] + GONE + UNCONFIRMED, 'person.type': ['user', 'owner', 'admin'], 'method': ['in_person', 'eid'],
            'document_valid_until': ['2031-01-01', '2099-12-31', '9999-12-31', '2020-01-01'], 'birth_date': ['2010-01-01', '2099-01-01', '1899-12-31', '2026-11-22'],
            'name_matches': ['false', 'nein', 0, 1], 'note': ['x' * 200, 'x' * 201] + LONG_TEXT})


def revoke_oracle(response):
    r = db.session.get(IdentityVerification, VER_ID)
    out = []
    if r.status != 'revoked':
        out.append(f'Status: {r.status!r}')
    if long_text(r.note, 200):
        out.append(f'Notiz: {type(r.note).__name__}, {len(str(r.note))} Zeichen')
    return out + side_problems()


fuzz('Ausweis widerrufen (Admin)', ('reason',), {'reason': 'Ausweis war nicht gueltig'},
     lambda body: (lambda: adm.post(f'/admin/verification/{VER_ID}/revoke', json=body, headers=adh)), revoke_oracle,
     lambda: (row_back(SNAP['ver']), adm_clean()), extra={'reason': ['x' * 200, 'x' * 201] + LONG_TEXT})


# ---- Zwei-Faktor zuruecksetzen (nur Super-Admin)
def totp_back():
    for snap in SNAP['totp']:
        row_back(snap)
    for snap in SNAP['persons']:
        row_back(snap)
    adm_clean()


def totp_oracle(response):
    body = LAST['body']
    out = id_problem(body.get('id'), 'Nummer')
    if body.get('person_type') not in ('user', 'owner'):
        out.append(f'Art akzeptiert: {body.get("person_type")!r}')
    wanted = {(t[2]['account_type'], t[2]['account_id']) for t in SNAP['totp']}
    now_rows = {(t.account_type, t.account_id) for t in AccountTotp.query.all()}
    lost = wanted - now_rows
    if lost - {(body.get('person_type'), record_id(body.get('id')))}:
        out.append(f'Zwei-Faktor einer anderen Person entfernt: {sorted(lost)[:3]}')
    return out + side_problems()


fuzz('Zwei-Faktor zuruecksetzen (Super-Admin)', ('person_type', 'id', 'reason'),
     {'person_type': 'user', 'id': INVITEE, 'reason': 'Handy verloren, Ausweis vor Ort geprueft'},
     rec(lambda body: (lambda: sup.post('/admin/2fa-reset', json=body, headers=sh))), totp_oracle, totp_back,
     extra={'id': [str(INVITEE), INVITEE, ANNA, 1], 'person_type': ['user', 'owner', 'admin'], 'reason': ['x' * 9, 'x' * 10, 'x' * 500, 'x' * 501] + LONG_TEXT})


# ---- Fall uebernehmen/abgeben, Community-Vorschlag, Admin-Recht
def assign_oracle(response):
    row = AdminCase.query.filter_by(case_type='org', case_id=ORG_ID).first()
    out = []
    if row is not None and row.assigned_admin_id not in (None, ADMIN_ID):
        out.append(f'Zustaendig: {row.assigned_admin_id!r}')
    return out + side_problems()


fuzz('Fall uebernehmen (Admin)', ('action',), {'action': 'take'}, lambda body: (lambda: adm.post(f'/admin/cases/org/{ORG_ID}/assign', json=body, headers=adh)),
     assign_oracle, adm_clean, extra={'action': ['take', 'release', 'Take']})


def community_oracle(response):
    e = db.session.get(Equipment, COM_ID)
    out = []
    if e.community_status not in (None, 'pending', 'rejected'):
        out.append(f'Status: {e.community_status!r}')
    try:
        req = json.loads(e.community_request or '{}')
    except ValueError:
        return ['Vorschlag ist kein JSON']
    note = req.get('decision_note')
    if long_text(note, 1000):
        out.append(f'Begruendung: {type(note).__name__}, {len(str(note))} Zeichen')
    if e.community_status == 'rejected' and not note:
        out.append('abgelehnt ohne Begruendung')
    if e.is_community_owned and e.community_status is not None:
        out.append(f'Community-Ort mit Status {e.community_status!r}')
    return out + side_problems()


fuzz('Community-Vorschlag entscheiden (Admin)', ('action', 'note'), {'action': 'reject', 'note': 'Quelle nicht nachvollziehbar'},
     lambda body: (lambda: adm.patch(f'/admin/community-requests/{COM_ID}', json=body, headers=adh)), community_oracle,
     lambda: (row_back(SNAP['com']), adm_clean()), extra={'action': ['approve', 'reject', 'Reject'], 'note': ['x' * 9, 'x' * 10, 'x' * 1000, 'x' * 1001] + LONG_TEXT})


def isadmin_oracle(response):
    u = db.session.get(User, PARTNER)
    body = LAST['body']
    out = []
    if not isinstance(u.is_admin, bool):
        out.append(f'is_admin: {u.is_admin!r}')
    if 'is_admin' in body and not isinstance(body['is_admin'], bool):
        out.append(f'is_admin als {body["is_admin"]!r} akzeptiert')
    return out + side_problems()


fuzz('Admin-Recht vergeben (Super-Admin)', ('is_admin', 'zzz'), {'is_admin': True},
     rec(lambda body: (lambda: sup.patch(f'/admin/user/{PARTNER}', json=body, headers=sh))), isadmin_oracle,
     lambda: (row_back(SNAP['partner']), adm_clean()), extra={'zzz': ['x' * 5001]})

for case_name, hits in reached.items():
    if hits == 0:
        note(case_name, '-', 'BLIND', None, 'kein einziger Aufruf kam durch -- die Grundanfrage ist ungueltig, die Sonde prueft hier nichts')
print(f'{calls[0]} Aufrufe, {sum(1 for h in reached.values() if h)} von {len(reached)} Wegen mit mindestens einem Treffer (2xx).')
if findings:
    print(f'\n{len(findings)} Funde:')
    for (case, field, kind), (count, sample) in sorted(findings.items()):
        print(f'  {kind:8} {case:20} {field:20} x{count}   {sample}')
    sys.exit(1)
print('\nKeine Abstuerze, kein gespeicherter Unsinn.')
