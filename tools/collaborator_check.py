#!/usr/bin/env python3
"""Kollaborateur-Regeln end-to-end pruefen (core/collaborators.py, routes/collaborations.py).

NUR LOKAL. Nutzt die lokalen Test-Daten (Anna = Nutzer 2 leitet Projekt 7, Lena = 6 und
"Test" = 5 lesen dort nur mit, Kira = Nutzer 7 + Anbieter 5, Admin = Nutzer 1). Aendert
Daten -- sichert die Datenbank deshalb vorher und stellt sie am Ende wieder her.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/collaborator_check.py
"""
import atexit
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


def _restore():   # auch nach einem Absturz mittendrin (GESAMTPRUEFUNG F21)
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')


atexit.register(_restore)
from datetime import datetime, timezone, timedelta
from app import app, db
from models import Collaboration, Project, ProjectMember
from flask_jwt_extended import create_access_token, get_csrf_token

results = []
def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))

def client(kind, pid):
    c = app.test_client(); h = {}
    if kind:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
            h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
        c.set_cookie('access_token_cookie', tok)
    return c, h

def email_seen(viewer, target_path):
    c, _ = client(*viewer)
    d = c.get(target_path).json or {}
    return bool(d.get('email'))

def set_status(pid, status):
    with app.app_context():
        Project.query.get(pid).status = status; db.session.commit()

ANNA, LENA, TEST, KIRA_USER, KIRA_OWNER, MAX = ('user', 2), ('user', 6), ('user', 5), ('user', 7), ('owner', 5), ('owner', 1)

print('\n== Automatisch: Projektleitung in laufendem Projekt 7 (planning) ==')
check('Anna (Leitung) sieht E-Mail von Lena (Mitglied, nur lesen)', email_seen(ANNA, '/user/6'))
check('Anna sieht E-Mail von Test (Mitglied, nur lesen)', email_seen(ANNA, '/user/5'))
check('Lena (nur lesen) sieht E-Mail von Anna NICHT', not email_seen(LENA, '/user/2'))
check('Lena sieht E-Mail von Test NICHT (beide nur lesen)', not email_seen(LENA, '/user/5'))
c, _ = client(*ANNA)
members = (c.get('/project/7/members').json or [])
lena_entry = [m for m in members if m.get('user_id') == 6]
lena_person = (lena_entry[0].get('user') if lena_entry else None) or {}
check('Schutzschicht: Mitgliederliste zeigt Anna die E-Mail von Lena', bool(lena_person.get('email')), lena_person.keys())
lst = c.get('/users').json or []
lena_list = next((u for u in lst if u.get('id') == 6), {})
check('Personen-Liste /users: Anna sieht Lenas E-Mail', bool(lena_list.get('email')), lena_list.get('email'))
test_list = next((u for u in lst if u.get('id') == 3), {})
check('Personen-Liste /users: geloeschtes Konto 3 ohne E-Mail', not test_list.get('email'))

set_status(7, 'completed')
check('Projekt abgeschlossen -> Anna sieht Lenas E-Mail nicht mehr', not email_seen(ANNA, '/user/6'))
set_status(7, 'cancelled')
check('Projekt abgesagt -> ebenfalls nicht', not email_seen(ANNA, '/user/6'))
set_status(7, 'active')
check('Projekt aktiv -> wieder sichtbar', email_seen(ANNA, '/user/6'))
with app.app_context():
    m = ProjectMember.query.filter_by(project_id=7, user_id=6).first(); m.permission_level = 'editor'; db.session.commit()
check('Lena zur Bearbeiterin befoerdert -> sieht jetzt Anna', email_seen(LENA, '/user/2'))
check('... und Test', email_seen(LENA, '/user/5'))
with app.app_context():
    m = ProjectMember.query.filter_by(project_id=7, user_id=6).first(); db.session.delete(m); db.session.commit()
check('Lena ausgetreten -> sieht Anna nicht mehr', not email_seen(LENA, '/user/2'))
check('... und Anna sieht Lena nicht mehr', not email_seen(ANNA, '/user/6'))

print('\n== Statistik + Abzeichen ==')
c, _ = client(*TEST)
ws = (c.get('/user/2').json or {}).get('work_stats')
check('Annas Profil hat work_stats', isinstance(ws, dict) and ws.get('projects', 0) >= 2, ws)
d = c.get('/collaboration/with/user/2').json or {}
check('Test <-> Anna: gemeinsames Projekt 7 im Abzeichen', [p['id'] for p in d.get('shared_projects', [])] == [7], d)
check('Status ohne Verbindung = none', d.get('status') == 'none', d)
d = client(*LENA)[0].get('/collaboration/with/user/2').json or {}
check('Lena (ausgetreten) hat kein gemeinsames Projekt mehr mit Anna', d.get('shared_projects') == [], d)
d = client(*ANNA)[0].get('/collaboration/with/owner/4').json or {}
check('Anna auf eigenem Shadow-Owner-Profil -> status self', d.get('status') == 'self', d)

print('\n== Manuell: Anfrage -> Annahme -> Beenden ==')
cl, hl = client(*LENA)
check('Lena sieht Kiras E-Mail vorher nicht', not email_seen(LENA, '/user/7'))
r = cl.post('/collaborations', json={'target_type': 'user', 'target_id': 7}, headers=hl)
check('Lena fragt Kira an -> 201', r.status_code == 201, (r.status_code, r.json))
cid = (r.json or {}).get('collaboration_id')
r = cl.post('/collaborations', json={'target_type': 'user', 'target_id': 7}, headers=hl)
check('doppelte Anfrage -> 409', r.status_code == 409, r.status_code)
r = cl.post('/collaborations', json={'target_type': 'owner', 'target_id': 5}, headers=hl)
check('Anfrage an Kiras Shadow-Owner = dieselbe Person -> 409', r.status_code == 409, (r.status_code, r.json))
check('vor Annahme: Lena sieht Kira noch nicht', not email_seen(LENA, '/user/7'))
ck, hk = client(*KIRA_OWNER)  # Kira antwortet ueber sein Anbieter-Konto
notif = [n for n in (ck.get('/my/notifications').json or []) if 'Kollaborations-Anfrage' in n.get('title', '')]
check('Kira hat die Benachrichtigung (auch ueber Shadow-Owner sichtbar)', bool(notif))
check('Kira sieht die Anfrage als pending_incoming', (ck.get('/collaboration/with/user/6').json or {}).get('status') == 'pending_incoming')
r = cl.patch(f'/collaborations/{cid}', json={'action': 'accept'}, headers=hl)
check('Lena kann ihre eigene Anfrage nicht selbst annehmen -> 403', r.status_code == 403, r.status_code)
r = ck.patch(f'/collaborations/{cid}', json={'action': 'accept'}, headers=hk)
check('Kira nimmt an -> 200 accepted', r.status_code == 200 and r.json.get('status') == 'accepted', (r.status_code, r.json))
check('Lena sieht jetzt Kiras E-Mail', email_seen(LENA, '/user/7'))
check('Kira sieht jetzt Lenas E-Mail', email_seen(KIRA_USER, '/user/6'))
check('auch ueber Kiras Anbieter-Profil', email_seen(LENA, '/equipment_owner/5'))
ids = cl.get('/my/collaborators').json or {}
check('/my/collaborators: Lena -> Kira (user 7 + owner 5)', 7 in ids.get('collaborator_user_ids', []) and 5 in ids.get('collaborator_owner_ids', []), ids)
mine = cl.get('/my/collaborations').json or {}
check('/my/collaborations listet Kira unter accepted', [p['id'] for p in mine.get('accepted', [])] == [7], mine)
check('/my/collaborations ohne Kontaktfelder', all('email' not in p and 'phone' not in p for p in mine.get('accepted', [])))
check('Dritte (Anna) sehen Kira dadurch nicht', not email_seen(ANNA, '/user/7'))
r = ck.delete(f'/collaborations/{cid}', headers=hk)
check('Kira beendet die Verbindung -> 200', r.status_code == 200, r.status_code)
check('danach sieht Lena Kiras E-Mail nicht mehr', not email_seen(LENA, '/user/7'))

print('\n== Blockieren beendet die Verbindung (F32) ==')
r = cl.post('/collaborations', json={'target_type': 'user', 'target_id': 7}, headers=hl)
cid2 = (r.json or {}).get('collaboration_id')
ck.patch(f'/collaborations/{cid2}', json={'action': 'accept'}, headers=hk)
check('wieder verbunden: Lena sieht Kiras E-Mail', email_seen(LENA, '/user/7'))
r = ck.post('/blocks', json={'target_type': 'user', 'target_id': 6}, headers=hk)
check('Kira blockiert Lena -> 201', r.status_code == 201, (r.status_code, r.json))
block_id = (r.json or {}).get('id')
check('danach sieht Lena Kiras E-Mail nicht mehr', not email_seen(LENA, '/user/7'))
r = cl.post('/collaborations', json={'target_type': 'user', 'target_id': 7}, headers=hl)
check('Lena kann Kira nicht mehr anfragen -> 403', r.status_code == 403, (r.status_code, r.json))
check('/blocks listet nur Kiras Blockierungen', [b['person_id'] for b in (ck.get('/blocks').json or [])] == [6])
ck.delete(f'/blocks/{block_id}', headers=hk)

print('\n== Blockieren bei gemeinsamem Projekt und Ausleihe (F43) ==')
from models import Cart as _Cart, CartItem as _CartItem, Equipment as _Eq, ProjectMember as _PM, RentalAgreement as _RA
with app.app_context():
    _proj = Project(title='Blockier-Testprojekt', status='planning', user_id=7)
    db.session.add(_proj)
    db.session.flush()
    db.session.add(_PM(project_id=_proj.id, user_id=6, permission_level='collaborator', status='active'))
    _eq = _Eq.query.filter_by(owner_id=5).first()
    def _ag(status, owner_decision):
        cart = _Cart(user_id=6, cart_name='Block-Test', cart_status='open'); db.session.add(cart); db.session.flush()
        it = _CartItem(cart_id=cart.id, equipment_id=_eq.id, quantity=1); db.session.add(it); db.session.flush()
        a = _RA(cart_item_id=it.id, user_id=6, owner_id=5, agreement_status=status, owner_decision=owner_decision,
                user_decision='accept' if owner_decision == 'accept' else 'created',
                rental_start_date='2026-12-01', rental_end_date='2026-12-02')
        db.session.add(a); db.session.flush()
        return a.id
    _active = _ag('active', 'accept')
    _pending = _ag('in-progress', 'pending')
    db.session.commit()
    _proj_id = _proj.id
check('Projektleitung Kira sieht Lenas Kontaktdaten (Stufe Kollaborateure)', email_seen(KIRA_USER, '/user/6'))
r = ck.post('/blocks', json={'target_type': 'user', 'target_id': 6}, headers=hk)
check('Kira blockiert Lena -> Antwort nennt laufende Ausleihe + gemeinsames Projekt',
      r.status_code == 201 and r.json.get('open_rentals') == 1 and any(p['id'] == _proj_id for p in r.json.get('shared_projects', [])), r.json)
check('… offene Anfrage von Lena automatisch abgelehnt', r.json.get('ended_requests') == 1, r.json)
with app.app_context():
    check('… Status der Anfrage: abgelehnt', _RA.query.get(_pending).agreement_status == 'Owner has DECLINED this agreement')
    check('… laufende Ausleihe bleibt', _RA.query.get(_active).agreement_status == 'active')
block_id2 = r.json.get('id')
check('Kontaktdaten trotz Projektleitung weg (Kira sieht Lenas E-Mail nicht mehr)', not email_seen(KIRA_USER, '/user/6'))
check('… und umgekehrt', not email_seen(LENA, '/user/7'))
r = cl.post('/thread/start', json={'recipient_type': 'user', 'recipient_id': 7, 'content': 'Wann bringe ich die Kamera zurück?'}, headers=hl)
check('Laufende Ausleihe: Lena kann Kira trotzdem schreiben (Rückgabe absprechen)', r.status_code in (200, 201), (r.status_code, r.json))
r = ck.post(f'/project/{_proj_id}/members', json={'user_id': 6}, headers=hk)
check('Einladen ins Projekt zwischen Blockierten -> 400', r.status_code == 400, (r.status_code, r.json))
with app.app_context():
    _RA.query.get(_active).agreement_status = 'completed'
    db.session.commit()
r = cl.post('/thread/start', json={'recipient_type': 'user', 'recipient_id': 7, 'content': 'Noch was?'}, headers=hl)
check('Nach der Rückgabe: Nachrichten wieder gesperrt', r.status_code == 403, (r.status_code, r.json))
ck.delete(f'/blocks/{block_id2}', headers=hk)

print('\n== Ablehnen + Wartezeit + Gegen-Anfrage ==')
r = cl.post('/collaborations', json={'target_type': 'user', 'target_id': 7}, headers=hl); cid = r.json.get('collaboration_id')
r = ck.patch(f'/collaborations/{cid}', json={'action': 'decline'}, headers=hk)
check('Kira lehnt ab -> declined', r.status_code == 200 and r.json.get('status') == 'declined')
r = cl.post('/collaborations', json={'target_type': 'user', 'target_id': 7}, headers=hl)
check('Lena fragt sofort wieder -> 429 mit Datum', r.status_code == 429 and r.json.get('retry_after'), (r.status_code, r.json))
check('Lena sieht Status declined_cooldown', (cl.get('/collaboration/with/user/7').json or {}).get('status') == 'declined_cooldown')
r = ck.post('/collaborations', json={'target_type': 'user', 'target_id': 6}, headers=hk)
check('Kira darf Lena selbst anfragen -> 201', r.status_code == 201, (r.status_code, r.json))
r = cl.post('/collaborations', json={'target_type': 'user', 'target_id': 7}, headers=hl)
check('Lena fragt zurueck -> offene Gegen-Anfrage wird angenommen', r.status_code == 200 and r.json.get('status') == 'accepted', (r.status_code, r.json))
with app.app_context():
    row = Collaboration.query.get(r.json['collaboration_id']); row.status = 'declined'
    row.requester_type, row.requester_id, row.target_type, row.target_id = 'user', 6, 'user', 7
    row.responded_at = datetime.utcnow() - timedelta(days=31); db.session.commit()
r = cl.post('/collaborations', json={'target_type': 'user', 'target_id': 7}, headers=hl)
check('nach 30 Tagen darf Lena wieder fragen -> 201', r.status_code == 201, (r.status_code, r.json))

print('\n== Grenzen ==')
r = cl.post('/collaborations', json={'target_type': 'user', 'target_id': 6}, headers=hl)
check('sich selbst anfragen -> 400', r.status_code == 400, r.status_code)
r = cl.post('/collaborations', json={'target_type': 'user', 'target_id': 1}, headers=hl)
check('Admin anfragen -> 404', r.status_code == 404, r.status_code)
r = cl.post('/collaborations', json={'target_type': 'user', 'target_id': 3}, headers=hl)
check('geloeschtes Konto anfragen -> 404', r.status_code == 404, r.status_code)
r = cl.post('/collaborations', json={'target_type': 'x', 'target_id': 'a'}, headers=hl)
check('Unsinn -> 400/404', r.status_code in (400, 404), r.status_code)
r = client(None, None)[0].post('/collaborations', json={'target_type': 'user', 'target_id': 7})
check('ohne Login -> 401', r.status_code == 401, r.status_code)
ca, ha = client(*ANNA)
r = ca.delete(f"/collaborations/{(cl.get('/collaboration/with/user/7').json or {}).get('collaboration_id')}", headers=ha)
check('Fremde (Anna) koennen Lenas Anfrage nicht loeschen -> 404', r.status_code == 404, r.status_code)
r = ck.delete(f"/collaborations/{(cl.get('/collaboration/with/user/7').json or {}).get('collaboration_id')}", headers=hk)
check('Kira kann offene Anfrage AN ihn nicht per DELETE wegmachen -> 400', r.status_code == 400, r.status_code)
c_admin = app.test_client()
with app.app_context():
    tok = create_access_token(identity={'id': 1, 'role': 'admin', 'is_super_admin': True},
                              additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
c_admin.set_cookie('access_token_cookie', tok)
check('Admin sieht weiterhin alles', bool((c_admin.get('/user/6').json or {}).get('email')))
check('Gast sieht keine E-Mail', not (client(None, None)[0].get('/user/6').json or {}).get('email'))

print(f"\n{sum(results)}/{len(results)} bestanden")

sys.exit(0 if all(results) else 1)
