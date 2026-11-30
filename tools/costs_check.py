#!/usr/bin/env python3
"""Kosten im Projekt teilen (core/project_costs.py, /project/<id>/expenses). NUR LOKAL; sichert die Datenbank und stellt
sie wieder her. Nutzt Projekt 9 "Stadtrand": Sara (Leitung), Jonas (Nur lesen).

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/costs_check.py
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
from datetime import datetime, timezone
from app import app, db
from flask_jwt_extended import create_access_token, get_csrf_token
from models import Project, ProjectExpense, SystemNotification, User

results = []
def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))

def client(kind, pid, admin=False):
    c = app.test_client()
    with app.app_context():
        tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': admin},
                                  additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
    c.set_cookie('access_token_cookie', tok)
    return c, h

PID = 9
try:
    with app.app_context():
        p = Project.query.get(PID)
        lead = next(m for m in p.members if m.permission_level == 'admin' and (m.status or 'active') == 'active')
        reader = next(m for m in p.members if m.permission_level == 'collaborator' and (m.status or 'active') == 'active')
        L_key, R_key = f'user:{lead.user_id}', f'user:{reader.user_id}'
        involved = {m.user_id for m in p.members if m.user_id} | {p.user_id}
        outsider = User.query.filter(~User.id.in_(involved), User.is_admin.is_(False)).first().id
        ProjectExpense.query.filter_by(project_id=PID).delete(); db.session.commit()
        lead_id, reader_id = lead.user_id, reader.user_id
    L, lh = client('user', lead_id)
    R, rh = client('user', reader_id)
    O, _ = client('user', outsider)
    A, ah = client('admin', 1, admin=True)
    url = f'/project/{PID}/expenses'

    check('Gast: 401', app.test_client().get(url).status_code == 401)
    check('Aussenstehende: 404', O.get(url).status_code == 404)
    check('Plattform-Admin ohne Mitgliedschaft: 404 (kein Team-Zugang)', A.get(url).status_code == 404)
    r = R.post(url, json={'title': 'Catering', 'amount_cents': 3000, 'split_among': [L_key, R_key]}, headers=rh)
    check('Nur-lesen-Mitglied traegt eigene Ausgabe ein', r.status_code == 201, r.json)
    bal = {b['key']: b['cents'] for b in r.json['balances']}
    check('Saldo: Jonas bekommt 15 €, Sara schuldet 15 €', bal.get(R_key) == 1500 and bal.get(L_key) == -1500, bal)
    check('Ausgleich-Vorschlag Sara -> Jonas 15 €', r.json['settle'] == [{'from': L_key, 'to': R_key, 'amount_cents': 1500}], r.json['settle'])
    check('Nur-lesen: nicht fuer andere eintragen (403)', R.post(url, json={'title': 'X', 'amount_cents': 100, 'paid_by': L_key, 'split_among': [R_key]}, headers=rh).status_code == 403)
    check('Betrag 0 -> 400', R.post(url, json={'title': 'X', 'amount_cents': 0, 'split_among': [R_key]}, headers=rh).status_code == 400)
    check('Betrag zu hoch -> 400', R.post(url, json={'title': 'X', 'amount_cents': 2_000_000, 'split_among': [R_key]}, headers=rh).status_code == 400)
    check('Person ausserhalb des Teams -> 400', R.post(url, json={'title': 'X', 'amount_cents': 100, 'split_among': [f'user:{outsider}']}, headers=rh).status_code == 400)
    check('Niemand gewaehlt -> 400', R.post(url, json={'title': 'X', 'amount_cents': 100, 'split_among': []}, headers=rh).status_code == 400)
    check('Ausgleich an sich selbst -> 400', L.post(url, json={'kind': 'payment', 'amount_cents': 100, 'split_among': [L_key]}, headers=lh).status_code == 400)
    r = L.post(url, json={'kind': 'payment', 'amount_cents': 1500, 'paid_by': L_key, 'split_among': [R_key]}, headers=lh)
    check('Ausgleich eingetragen -> alles ausgeglichen', r.status_code == 201 and r.json['balances'] == [] and r.json['settle'] == [], r.json)
    with app.app_context():
        check('Empfaenger:in bekommt Glocke', SystemNotification.query.filter_by(recipient_id=reader_id, recipient_type='user', title='💶 Ausgleich eingetragen').count() >= 1)
    r = L.post(url, json={'title': 'Kleinkram', 'amount_cents': 10, 'paid_by': R_key, 'split_among': [L_key, R_key]}, headers=lh)
    check('Leitung darf fuer andere eintragen', r.status_code == 201, r.json)
    check('Rest-Cent fair verteilt (Summe der Salden = 0)', sum(b['cents'] for b in r.json['balances']) == 0, r.json['balances'])
    with app.app_context():
        own = ProjectExpense.query.filter_by(project_id=PID, created_by=R_key).first().id
        foreign = ProjectExpense.query.filter_by(project_id=PID, created_by=L_key).first().id
    check('Nur-lesen loescht fremden Eintrag nicht (403)', R.delete(f'{url}/{foreign}', headers=rh).status_code == 403)
    check('Eigenen Eintrag loeschen -> 204', R.delete(f'{url}/{own}', headers=rh).status_code == 204)
    check('Leitung loescht jeden Eintrag -> 204', L.delete(f'{url}/{foreign}', headers=lh).status_code == 204)
finally:
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
