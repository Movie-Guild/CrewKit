#!/usr/bin/env python3
"""Mitbringen + "Wer darf anfragen" (7.11.2026, Paket 2 "Wirksam", core/request_gate.py):
  - Feld who_may_request: anlegen/aendern/pruefen, in Liste und Detail
  - "Ich bringe es selbst mit" (availability_type with_owner, Art Equipment) wird NICHT verliehen: Direktanfrage,
    Korb-Position und Projekt-Bedarf; stattdessen Einladung ins Projekt (zusagen -> gesichert, absagen -> gesucht)
  - Studios/Drehorte mit "Ich bin vor Ort" bleiben buchbar; bestehende Ausleihen bleiben unberuehrt
  - nur Ausweis geprueft / nur Bekannte (Verbindung, gemeinsames Projekt, gleiche Institution, fruehere Ausleihe)
  - request_gate im Detail (Gast: nichts Persoenliches)
NUR LOKAL. Sichert die Datenbank vorher und stellt sie danach wieder her (auch nach einem Absturz).

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/bring_gate_check.py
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
from core.bring_hint import BODY as HINT_BODY, RUN_NAME as HINT_RUN, TITLE as HINT_TITLE, _lend_owner_ids, announce_bring_option  # noqa: E402
from core.request_gate import BRING_ONLY_TEXT, KNOWN_TEXT, VERIFIED_TEXT  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from models import (Collaboration, Equipment, IdentityVerification, MaintenanceRun, Organization, OrgMember,  # noqa: E402
                    ProjectEquipment, ProjectMember, RentalAgreement, SystemNotification)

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
anna, ah = client('user', 2)        # fremd, ohne Ausweis
Kira, kh = client('user', 7)        # Ausweis geprueft (lokale DB)
jonas, jh = client('user', 9)       # fremd
mia, mih = client('user', 10)       # fremd
paul, ph = client('user', 11)       # fremd
lena, lh = client('user', 6)        # fremd (bleibt es bis zur Verbindung)
sara, sh = client('user', 12)       # fremd, ohne Ausweis (Projekt-Bedarf)
guest, _ = client()
ANNA, KIRA, JONAS, MIA, PAUL, LENA = 2, 7, 9, 10, 11, 6


def day(n):
    return (date.today() + timedelta(days=n)).isoformat()


COUNTER = [0]
BASE = {'name': 'Prüf-Kamera', 'type': 'Kamera', 'state': 'Nordrhein-Westfalen', 'city': 'Köln', 'postal_code': '50667',
        'owner_id': 1, 'totalQuantity': 3, 'availableQuantity': 3, 'availability_type': 'freely_rentable'}


def make_listing(**extra):
    COUNTER[0] += 1
    r = call(max_, 'post', '/equipment', json={**BASE, 'name': f'Prüf-Kamera {COUNTER[0]}', **extra}, headers=mh)
    eid = (r.json or {}).get('equipment', {}).get('id')
    if r.status_code != 201 or not eid:
        sys.exit(f'Anzeige anlegen schlug fehl: {r.status_code} {r.json}')
    call(max_, 'post', '/equipment/price', json={'equipment_id': eid, 'daily_rate': 10}, headers=mh)
    return eid


def book(c, h, uid, eid, n):
    return call(c, 'post', '/direct/booking', headers=h, json={
        'equipment_id': eid, 'user_id': uid, 'rental_start_date': day(n), 'rental_end_date': day(n + 1), 'quantity': 1})


def cart_add(c, h, uid, eid):
    cart = call(c, 'post', '/carts', json={'cart_name': 'Prüfkorb', 'cart_status': 'active', 'user_id': uid}, headers=h).json
    return call(c, 'post', f"/cart/{cart['id']}", headers=h,
                json={'equipment_id': eid, 'quantity': 1, 'rental_rate': 'daily', 'rental_length': 2})


def gate_text(r):
    return (r.json or {}).get('error')


print('\n== Feld who_may_request: anlegen, aendern, pruefen ==')
EQ_V = make_listing(who_may_request='verified')
with app.app_context():
    check('Anlegen mit "verified" wird gespeichert', Equipment.query.get(EQ_V).who_may_request == 'verified')
    check('ohne Angabe: Standard "all"', Equipment.query.get(make_listing()).who_may_request == 'all')
for bad in ('quatsch', ['all'], {'a': 1}, 5, True, 'ALL'):
    r = call(max_, 'post', '/equipment', json={**BASE, 'who_may_request': bad}, headers=mh)
    check(f'Anlegen mit {bad!r} -> 400', r.status_code == 400, (r.status_code, r.json))
    r = call(max_, 'patch', f'/equipment/{EQ_V}', json={'who_may_request': bad}, headers=mh)
    check(f'Aendern auf {bad!r} -> 400', r.status_code == 400, (r.status_code, r.json))
r = call(max_, 'patch', f'/equipment/{EQ_V}', json={'who_may_request': 'known'}, headers=mh)
with app.app_context():
    check('Aendern auf "known" -> 200/202 und gespeichert', r.status_code in (200, 202) and Equipment.query.get(EQ_V).who_may_request == 'known', (r.status_code, r.json))
check('fremde Anzeige aendern -> 403', call(anna, 'patch', f'/equipment/{EQ_V}', json={'who_may_request': 'all'}, headers=ah).status_code == 403)
call(max_, 'patch', f'/equipment/{EQ_V}', json={'who_may_request': 'verified'}, headers=mh)
detail = call(guest, 'get', f'/equipment/{EQ_V}').json or {}
check('Detail (Gast) zeigt Feld und request_gate ohne Persoenliches',
      detail.get('who_may_request') == 'verified' and detail.get('request_gate') == {'bring_only': False, 'mode': 'verified', 'allowed': None, 'message': None, 'reason': None},
      detail.get('request_gate'))
listing = call(guest, 'get', '/equipment?per_page=300').json
items = listing if isinstance(listing, list) else (listing or {}).get('items', [])
check('Liste enthaelt who_may_request', any(i.get('id') == EQ_V and i.get('who_may_request') == 'verified' for i in items))

print('\n== "Ich bringe es selbst mit": keine Leihe (Direktanfrage, Korb) ==')
EQ_BRING = make_listing(availability_type='with_owner')
r = book(anna, ah, ANNA, EQ_BRING, 30)
check('Direktanfrage -> 400 mit dem Hinweis "kommt mit"', r.status_code == 400 and gate_text(r) == BRING_ONLY_TEXT, (r.status_code, r.json))
r = cart_add(anna, ah, ANNA, EQ_BRING)
check('Korb-Position -> 403 mit dem Hinweis', r.status_code == 403 and gate_text(r) == BRING_ONLY_TEXT, (r.status_code, r.json))
with app.app_context():
    from models import CartItem
    check('keine Ausleihe entstanden', RentalAgreement.query.join(CartItem, CartItem.id == RentalAgreement.cart_item_id)
          .filter(CartItem.equipment_id == EQ_BRING).count() == 0)
detail = call(anna, 'get', f'/equipment/{EQ_BRING}').json or {}
gate = detail.get('request_gate') or {}
check('Detail (Anna): bring_only, nicht erlaubt', gate.get('bring_only') is True and gate.get('allowed') is False and gate.get('message') == BRING_ONLY_TEXT, gate)
check('Detail (Gast): bring_only, allowed None', (call(guest, 'get', f'/equipment/{EQ_BRING}').json or {}).get('request_gate', {}).get('allowed') is None)
EQ_STUDIO = make_listing(listing_type='studio', availability_type='with_owner', type='Studio')
r = book(anna, ah, ANNA, EQ_STUDIO, 30)
check('Studio mit "Ich bin vor Ort" bleibt buchbar (kein Gate-Text)', gate_text(r) not in (BRING_ONLY_TEXT, VERIFIED_TEXT, KNOWN_TEXT), (r.status_code, r.json))

print('\n== Bestehende Ausleihen bleiben, nur NEUE Anfragen werden gesperrt ==')
EQ_LEND = make_listing()
r = book(anna, ah, ANNA, EQ_LEND, 40)
AGR = (r.json or {}).get('id') or (r.json or {}).get('agreement', {}).get('id')
check('Anna fragt an (Verleih) -> 201', r.status_code == 201, (r.status_code, r.json))
r = call(max_, 'patch', f'/equipment/{EQ_LEND}', json={'availability_type': 'with_owner'}, headers=mh)
check('Max stellt auf "bringe ich mit" um -> 200/202', r.status_code in (200, 202), (r.status_code, r.json))
with app.app_context():
    left = RentalAgreement.query.filter_by(user_id=ANNA, owner_id=1, agreement_status='in-progress').count()
check('Annas Anfrage bleibt offen', left >= 1, left)
r = book(Kira, kh, KIRA, EQ_LEND, 44)
check('neue Anfrage (Kira) -> 400 "kommt mit"', r.status_code == 400 and gate_text(r) == BRING_ONLY_TEXT, (r.status_code, r.json))

print('\n== Einladung statt Leihe: Projekt-Bedarf ==')
r = call(anna, 'post', '/projects', json={'title': 'Prüf-Dreh Mitbringen', 'user_id': ANNA, 'status': 'planning'}, headers=ah)
PID = (r.json or {}).get('id')
check('Projekt anlegen -> 201', r.status_code == 201 and PID, (r.status_code, r.json))
r = call(anna, 'post', f'/project/{PID}/equipment', json={'equipment_id': EQ_BRING}, headers=ah)
PE = (r.json or {}).get('id')
check('Bedarf mit dem Geraet anlegen -> 201', r.status_code in (200, 201) and PE, (r.status_code, r.json))
with app.app_context():
    cnt_agreements = RentalAgreement.query.count()
r = call(anna, 'post', f'/project/{PID}/equipment/{PE}/request', json={}, headers=ah)
check('Anfragen -> 201, bring_along, Stand "angefragt"', r.status_code == 201 and (r.json or {}).get('bring_along') is True and r.json.get('pe_status') == 'requested', (r.status_code, r.json))
with app.app_context():
    members = ProjectMember.query.filter_by(project_id=PID, owner_id=1).all()
    note = SystemNotification.query.filter_by(recipient_id=1, recipient_type='owner').order_by(SystemNotification.id.desc()).first()
    check('Max ist EINGELADEN (nicht im Team)', len(members) == 1 and members[0].status == 'invited', [(m.status) for m in members])
    check('keine Ausleihe angelegt', RentalAgreement.query.count() == cnt_agreements)
    check('Glocke an Max nennt das Geraet', note is not None and 'Gebraucht wird dein Gerät' in note.body, note.body if note else None)
# 28.11.2026: Einladung nennt das eigene Geraet (viewer.brings), das Team sieht "Einladung statt Anfrage" (bring_along); nichts fuer Fremde
with app.app_context():
    bring_name = Equipment.query.get(EQ_BRING).name
d = call(max_, 'get', f'/project/{PID}').json or {}
check('Max (eingeladen) sieht sein Geraet in der Einladung', (d.get('viewer') or {}).get('brings') == [bring_name], (d.get('viewer') or {}).get('brings'))
d = call(anna, 'get', f'/project/{PID}').json or {}
check('Team sieht den Bedarf als Einladung (bring_along)', any(n.get('id') == PE and n.get('bring_along') is True for n in d.get('equipment_needs') or []), d.get('equipment_needs'))
check('Projektleitung: brings leer (nicht ihr Geraet)', (d.get('viewer') or {}).get('brings') == [], (d.get('viewer') or {}).get('brings'))
d = call(Kira, 'get', f'/project/{PID}').json or {}
check('Fremde: brings leer, kein bring_along', (d.get('viewer') or {}).get('brings') in ([], None)
      and not any('bring_along' in n for n in d.get('equipment_needs') or []), (d.get('viewer'), d.get('equipment_needs')))
with app.app_context():
    from core.related import related_for
    from core.request_gate import bring_only as _bring
    rel = related_for(Equipment.query.get(EQ_BRING), limit=50)
    check('"Passt dazu" beim Mitbringen: kein "eine Abholung"', not any('Abholung' in i['reason'] for i in rel), [i['reason'] for i in rel])
    lend_src = next((e for e in Equipment.query.filter_by(owner_id=1, listing_type='equipment', intent='offer', is_active=True).all() if not _bring(e)), None)
    rel2 = related_for(lend_src, limit=50) if lend_src else []
    check('"eine Abholung" nur zwischen zwei Leih-Anzeigen', all(not _bring(Equipment.query.get(i['id'])) for i in rel2 if 'Abholung' in i['reason']), [(i['id'], i['reason']) for i in rel2])
r = call(anna, 'post', f'/project/{PID}/equipment/{PE}/request', json={}, headers=ah)
with app.app_context():
    check('zweites Anfragen: keine zweite Einladung', ProjectMember.query.filter_by(project_id=PID, owner_id=1).count() == 1 and r.status_code in (200, 201, 409), (r.status_code, r.json))
r = call(max_, 'post', f'/project/{PID}/invitation', json={'action': 'accept'}, headers=mh)
with app.app_context():
    pe = ProjectEquipment.query.get(PE)
    mem = ProjectMember.query.filter_by(project_id=PID, owner_id=1).first()
    check('Max sagt zu -> im Team, Bedarf "gesichert"', r.status_code == 200 and mem.status == 'active' and pe.status == 'secured', (r.status_code, mem.status, pe.status))
r = call(anna, 'post', f'/project/{PID}/equipment/{PE}/request', json={}, headers=ah)
check('schon gesichert -> 409', r.status_code == 409, (r.status_code, r.json))
with app.app_context():
    mid = ProjectMember.query.filter_by(project_id=PID, owner_id=1).first().id
r = call(max_, 'delete', f'/project/{PID}/members/{mid}', headers=mh)
with app.app_context():
    check('Max verlaesst das Projekt -> sein Geraet ist wieder "gesucht"', r.status_code in (200, 204) and ProjectEquipment.query.get(PE).status == 'needed',
          (r.status_code, ProjectEquipment.query.get(PE).status))

r = call(anna, 'post', '/projects', json={'title': 'Prüf-Dreh Absage', 'user_id': ANNA, 'status': 'planning'}, headers=ah)
PID2 = r.json.get('id')
PE2 = call(anna, 'post', f'/project/{PID2}/equipment', json={'equipment_id': EQ_BRING}, headers=ah).json.get('id')
call(anna, 'post', f'/project/{PID2}/equipment/{PE2}/request', json={}, headers=ah)
r = call(max_, 'post', f'/project/{PID2}/invitation', json={'action': 'decline'}, headers=mh)
with app.app_context():
    check('Max sagt ab -> Bedarf wieder "gesucht"', r.status_code == 200 and ProjectEquipment.query.get(PE2).status == 'needed', (r.status_code, ProjectEquipment.query.get(PE2).status))
r = call(anna, 'post', f'/project/{PID2}/equipment/{PE2}/request', json={}, headers=ah)
check('neue Einladung nach Absage (unter 7 Tagen) -> abgewiesen', r.status_code in (400, 409) and 'abgelehnt' in (gate_text(r) or ''), (r.status_code, r.json))

r = call(max_, 'post', '/projects', json={'title': 'Prüf-Dreh Eigenes', 'owner_id': 1, 'status': 'planning'}, headers=mh)
PID3 = (r.json or {}).get('id')
if PID3:
    PE3 = call(max_, 'post', f'/project/{PID3}/equipment', json={'equipment_id': EQ_BRING}, headers=mh).json.get('id')
    r = call(max_, 'post', f'/project/{PID3}/equipment/{PE3}/request', json={}, headers=mh)
    with app.app_context():
        selfinv = ProjectMember.query.filter_by(project_id=PID3, owner_id=1, status='invited').count()
    check('eigenes Geraet im eigenen Projekt: keine Einladung an sich selbst', selfinv == 0 and (r.json or {}).get('bring_along') is not True, (r.status_code, r.json))

r = call(anna, 'post', '/projects', json={'title': 'Prüf-Dreh Einladung bleibt', 'user_id': ANNA, 'status': 'planning'}, headers=ah)
PID4 = r.json.get('id')
PE4 = call(anna, 'post', f'/project/{PID4}/equipment', json={'equipment_id': EQ_BRING}, headers=ah).json.get('id')
call(anna, 'post', f'/project/{PID4}/equipment/{PE4}/request', json={}, headers=ah)
CID = call(anna, 'post', f'/project/{PID4}/crew', json={'role_name': 'Kamera'}, headers=ah).json.get('id')
call(anna, 'patch', f'/project/{PID4}/crew/{CID}', json={'owner_id': 1}, headers=ah)
r = call(anna, 'patch', f'/project/{PID4}/crew/{CID}', json={'owner_id': None, 'user_id': None}, headers=ah)
with app.app_context():
    inv = ProjectMember.query.filter_by(project_id=PID4, owner_id=1).first()
    check('Rolle zurueckgenommen, aber das Geraet wartet noch: Einladung bleibt', inv is not None and inv.status == 'invited', (r.status_code, inv and inv.status))

print('\n== Nur Ausweis geprueft ==')
r = book(anna, ah, ANNA, EQ_V, 50)
check('Anna (ohne Ausweis) -> 400 "geprueften Ausweis"', r.status_code == 400 and gate_text(r) == VERIFIED_TEXT, (r.status_code, r.json))
r = cart_add(anna, ah, ANNA, EQ_V)
check('Korb-Position (ohne Ausweis) -> 403', r.status_code == 403 and gate_text(r) == VERIFIED_TEXT, (r.status_code, r.json))
check('Kira (Ausweis geprueft) darf -> 201', book(Kira, kh, KIRA, EQ_V, 52).status_code == 201)
d = (call(anna, 'get', f'/equipment/{EQ_V}').json or {}).get('request_gate') or {}
check('Detail (Anna): nicht erlaubt mit Text', d.get('allowed') is False and d.get('message') == VERIFIED_TEXT, d)
d = (call(Kira, 'get', f'/equipment/{EQ_V}').json or {}).get('request_gate') or {}
check('Detail (Kira): erlaubt', d.get('allowed') is True and d.get('message') is None, d)
with app.app_context():
    now = datetime.utcnow()
    db.session.add(IdentityVerification(person_type='user', person_id=JONAS, method='in_person', status='verified', verified_at=now,
                                        expires_at=now + timedelta(days=300)))
    db.session.add(IdentityVerification(person_type='user', person_id=MIA, method='in_person', status='verified', verified_at=now - timedelta(days=500),
                                        expires_at=now - timedelta(days=5)))
    db.session.commit()
check('Jonas (frisch geprueft) darf -> 201', book(jonas, jh, JONAS, EQ_V, 54).status_code == 201)
r = book(mia, mih, MIA, EQ_V, 56)
check('Mia (Pruefung abgelaufen) -> 400', r.status_code == 400 and gate_text(r) == VERIFIED_TEXT, (r.status_code, r.json))

print('\n== Nur Bekannte ==')
EQ_K = make_listing(who_may_request='known')
r = book(lena, lh, LENA, EQ_K, 60)
check('Lena (fremd) -> 400 "nur Bekannte"', r.status_code == 400 and gate_text(r) == KNOWN_TEXT, (r.status_code, r.json))
check('Korb-Position (fremd) -> 403', cart_add(lena, lh, LENA, EQ_K).status_code == 403)
with app.app_context():
    row = Collaboration(requester_type='user', requester_id=LENA, target_type='owner', target_id=1, status='pending')
    db.session.add(row)
    db.session.commit()
    row_id = row.id
check('Verbindung nur angefragt -> weiter 400', book(lena, lh, LENA, EQ_K, 62).status_code == 400)
with app.app_context():
    Collaboration.query.get(row_id).status = 'declined'
    db.session.commit()
check('Verbindung abgelehnt -> weiter 400', book(lena, lh, LENA, EQ_K, 64).status_code == 400)
with app.app_context():
    Collaboration.query.get(row_id).status = 'accepted'
    db.session.commit()
r = book(lena, lh, LENA, EQ_K, 66)
check('Verbindung bestaetigt -> Lena darf (201)', r.status_code == 201, (r.status_code, r.json))
d = (call(lena, 'get', f'/equipment/{EQ_K}').json or {}).get('request_gate') or {}
check('Detail (Lena): erlaubt', d.get('allowed') is True, d)

r = call(jonas, 'post', '/projects', json={'title': 'Prüf-Dreh gemeinsam', 'user_id': JONAS, 'status': 'planning'}, headers=jh)
GP = (r.json or {}).get('id')
call(jonas, 'post', f'/project/{GP}/members', json={'owner_id': 1}, headers=jh)
check('Jonas (fremd) vor dem gemeinsamen Projekt -> 400', book(jonas, jh, JONAS, EQ_K, 70).status_code == 400)
call(max_, 'post', f'/project/{GP}/invitation', json={'action': 'accept'}, headers=mh)
check('gemeinsames Projekt -> Jonas darf (201)', book(jonas, jh, JONAS, EQ_K, 72).status_code == 201)

with app.app_context():
    org = Organization.query.filter_by(status='active').first()
    db.session.add(OrgMember(org_id=org.id, person_type='user', person_id=MIA, role='member', status='active'))
    db.session.add(OrgMember(org_id=org.id, person_type='owner', person_id=1, role='member', status='active'))
    db.session.commit()
check('gleiche Institution -> Mia darf (201)', book(mia, mih, MIA, EQ_K, 74).status_code == 201)

EQ_OLD = make_listing()
r = book(paul, ph, PAUL, EQ_OLD, 80)
check('Paul leiht frueher bei Max (201)', r.status_code == 201, (r.status_code, r.json))
check('Paul vorher fremd -> 400', book(paul, ph, PAUL, EQ_K, 82).status_code == 400)
with app.app_context():
    for a in RentalAgreement.query.filter_by(user_id=PAUL, owner_id=1).all():
        a.agreement_status = 'completed'
    db.session.commit()
check('frühere abgeschlossene Ausleihe -> Paul darf (201)', book(paul, ph, PAUL, EQ_K, 84).status_code == 201)

print('\n== Projekt-Bedarf als Leihe: dieselbe Sperre (fremd, ohne Ausweis) ==')
r = call(sara, 'post', '/projects', json={'title': 'Prüf-Dreh Leihe', 'user_id': 12, 'status': 'planning'}, headers=sh)
SP = (r.json or {}).get('id')
call(sara, 'post', f'/project/{SP}/dates', json={'date': day(90)}, headers=sh)
with app.app_context():
    sara_before = RentalAgreement.query.filter_by(user_id=12).count()
for eid, text, label in ((EQ_V, VERIFIED_TEXT, 'nur Ausweis geprueft'), (EQ_K, KNOWN_TEXT, 'nur Bekannte')):
    pe = call(sara, 'post', f'/project/{SP}/equipment', json={'equipment_id': eid}, headers=sh).json.get('id')
    r = call(sara, 'post', f'/project/{SP}/equipment/{pe}/request', json={}, headers=sh)
    check(f'Bedarf anfragen ({label}) -> 400 mit dem Hinweis', r.status_code == 400 and gate_text(r) == text, (r.status_code, r.json))
with app.app_context():
    check('keine Ausleihe fuer Sara entstanden', RentalAgreement.query.filter_by(user_id=12).count() == sara_before)

print('\n== Crew-Liste: "Bringt mit" ==')
people = call(anna, 'get', '/people?per_page=60').json or {}
max_card = next((p for p in people.get('items', []) if p.get('_type') == 'owner' and p.get('id') == 1), None)
check('Max erscheint mit brings ["Kamera"]', max_card is not None and max_card.get('brings') == ['Kamera'], (max_card or {}).get('brings'))
others = [p for p in people.get('items', []) if p is not max_card]
check('alle Karten haben das Feld brings (Liste)', all(isinstance(p.get('brings'), list) for p in people.get('items', [])) and others is not None)
flt = call(anna, 'get', '/people?bringt=1&per_page=60').json or {}
check('Filter bringt=1: nur Personen mit Geraet (Max dabei, total passt)',
      flt.get('items') and all(p.get('brings') for p in flt['items']) and any(p.get('id') == 1 and p.get('_type') == 'owner' for p in flt['items'])
      and flt.get('total') == len(flt['items']), (flt.get('total'), len(flt.get('items', []))))
check('Gast sieht die Crew-Liste weiter nicht (401)', call(guest, 'get', '/people?bringt=1').status_code == 401)
with app.app_context():
    BRINGERS = [e.id for e in Equipment.query.filter_by(owner_id=1, availability_type='with_owner', listing_type='equipment', is_active=True).all()]
    for e in Equipment.query.filter(Equipment.id.in_(BRINGERS)):
        e.is_active = False
    db.session.commit()
card = next((p for p in (call(anna, 'get', '/people?per_page=60').json or {}).get('items', []) if p.get('_type') == 'owner' and p.get('id') == 1), {})
check('abgeschaltete Anzeige zaehlt nicht mehr', card.get('brings') == [], card.get('brings'))
own = next((p for p in (call(max_, 'get', '/people?per_page=60').json or {}).get('items', []) if p.get('_type') == 'owner' and p.get('id') == 1), None)
check('auch in der eigenen Karte zaehlt eine abgeschaltete Anzeige nicht (Verwalter sieht sie sonst)', own is None or own.get('brings') == [], (own or {}).get('brings'))
with app.app_context():
    for e in Equipment.query.filter(Equipment.id.in_(BRINGERS)):
        e.is_active = True
        e.moderation_hidden_at = datetime.utcnow()
    db.session.commit()
card = next((p for p in (call(anna, 'get', '/people?per_page=60').json or {}).get('items', []) if p.get('_type') == 'owner' and p.get('id') == 1), {})
check('von der Moderation ausgeblendete Anzeige zaehlt nicht', card.get('brings') == [], card.get('brings'))
with app.app_context():
    for e in Equipment.query.filter(Equipment.id.in_(BRINGERS)):
        e.moderation_hidden_at = None
    db.session.commit()

print('\n== Vertrauens-Karte (Anfrage-Karte fuer Verleihende) ==')
check('Gast -> 401', call(guest, 'get', '/trust-card/user/7').status_code == 401)
check('ungueltige Art -> 400', call(max_, 'get', '/trust-card/quatsch/7').status_code == 400)
check('Konto geloescht (Nummer 3) -> 404', call(max_, 'get', '/trust-card/user/3').status_code == 404)
check('unbekannte Nummer -> 404', call(max_, 'get', '/trust-card/user/99999').status_code == 404)
r = call(max_, 'get', '/trust-card/user/7')
d = r.json or {}
check('Max sieht Kira (hat bei ihm angefragt): Ausweis geprueft, Zahlen, Beziehung',
      r.status_code == 200 and d.get('relation') == 'related' and d.get('verified') is True and isinstance(d.get('completed'), int)
      and isinstance(d.get('shared_projects'), int) and isinstance(d.get('known_reasons'), list) and d.get('member_since'), d)
d = (call(anna, 'get', '/trust-card/user/9').json or {})
check('Fremde (Anna -> Jonas, keine Anfrage): nur Abzeichen und "dabei seit"',
      d.get('relation') in ('other', 'related') and (d.get('relation') == 'related' or ('completed' not in d and 'known_reasons' not in d and 'shared_projects' not in d)), d)
d = (call(anna, 'get', '/trust-card/user/2').json or {})
check('eigene Karte: relation "self" mit Zahlen', d.get('relation') == 'self' and 'completed' in d and 'known_reasons' not in d, d)
d = (call(max_, 'get', '/trust-card/user/12').json or {})
check('Sara hat nichts mit Max: keine Beziehung, keine Zahlen', d.get('relation') == 'other' and 'completed' not in d, d)

print('\n== Einmaliger Hinweis "Selbst mitbringen" (Nachtjob) ==')
with app.app_context():
    # frisch beginnen: lief der Nachtjob in der Entwicklungs-Datenbank schon (Server ueber Nacht an), zaehlten alte Glocken mit
    SystemNotification.query.filter_by(title=HINT_TITLE).delete()
    MaintenanceRun.query.filter_by(name=HINT_RUN).delete()
    db.session.commit()
    expected = [o for o in _lend_owner_ids() if o != 1]
    before = SystemNotification.query.filter_by(title=HINT_TITLE).count()
    sent = announce_bring_option(log=lambda *a: None)
    after = SystemNotification.query.filter_by(title=HINT_TITLE).count()
    got = {n.recipient_id for n in SystemNotification.query.filter_by(title=HINT_TITLE).all()}
    check('Glocken gehen nur an Anbieter:innen mit Verleih-Anzeige (ohne Max, ohne System-Konten)',
          sent == after - before and sent > 0 and 1 not in got and 10 not in got and 11 not in got and got <= set(expected), (sent, sorted(got), expected))
    check('jede Person genau eine Glocke', after - before == len(got))
    check('Text nennt "Ich bringe es selbst mit"', 'Ich bringe es selbst mit' in HINT_BODY)
    check('zweiter Lauf: nichts mehr (Marker)', announce_bring_option(log=lambda *a: None) == 0
          and SystemNotification.query.filter_by(title=HINT_TITLE).count() == after)

print('\n== Einladungs-Grenze: 40 pro Tag und Konto, gemeinsamer Zaehler mit "Ins Team einladen" ==')
limiter.enabled = True
limiter.reset()
r = call(paul, 'post', '/projects', json={'title': 'Prüf-Dreh Grenze', 'user_id': PAUL, 'status': 'planning'}, headers=ph)
LP = (r.json or {}).get('id')
LPE = call(paul, 'post', f'/project/{LP}/equipment', json={'equipment_id': EQ_BRING}, headers=ph).json.get('id')
codes = [call(paul, 'post', f'/project/{LP}/equipment/{LPE}/request', json={}, headers=ph).status_code for _ in range(41)]
check('die ersten 40 Einladungs-Anfragen gehen durch', all(c in (200, 201) for c in codes[:40]), codes[:40])
check('die 41. am selben Tag -> 429', codes[40] == 429, codes[40])
r = call(paul, 'post', f'/project/{LP}/members', json={'user_id': 6}, headers=ph)
check('derselbe Zaehler: "Ins Team einladen" -> 429', r.status_code == 429, r.status_code)
SPE = call(paul, 'post', f'/project/{LP}/equipment', json={'equipment_id': EQ_OLD}, headers=ph).json.get('id')   # EQ_OLD wird verliehen
r = call(paul, 'post', f'/project/{LP}/equipment/{SPE}/request', json={}, headers=ph)
check('eine Leih-Anfrage (keine Einladung) zaehlt nicht mit', r.status_code != 429, r.status_code)
limiter.reset()
limiter.enabled = False

print('\n== Aufraeumen ==')
ok = all(results)
print(f"\n{sum(results)}/{len(results)} OK" if ok else f"\n{sum(results)}/{len(results)} -- FEHLER")
sys.exit(0 if ok else 1)
