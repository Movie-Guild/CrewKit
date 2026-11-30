#!/usr/bin/env python3
"""Crew-Verfuegbarkeit (available_days/from/note, core/profile_fields.py + core/privacy.py). NUR LOKAL; sichert die
Datenbank und stellt sie wieder her. Anna = Nutzer 2.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/availability_check.py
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
from datetime import date, datetime, timezone
from app import app, db
from flask_jwt_extended import create_access_token, get_csrf_token
from models import EquipmentOwner, User

results = []
def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))

def client(kind, pid):
    c = app.test_client()
    with app.app_context():
        tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                  additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
    c.set_cookie('access_token_cookie', tok)
    return c, h

try:
    anna, ah = client('user', 2)
    r = anna.patch('/user/2', json={'available_days': 'sa,mo,so', 'available_from': '2026-11-01', 'available_note': '  abends   und Wochenende '}, headers=ah)
    check('Speichern -> 202', r.status_code == 202, r.json)
    with app.app_context():
        u = User.query.get(2)
        check('Tage sortiert gespeichert', u.available_days == 'mo,sa,so', u.available_days)
        check('Datum als Datum', u.available_from == date(2026, 11, 1), u.available_from)
        check('Notiz bereinigt', u.available_note == 'abends und Wochenende', u.available_note)
    anna.patch('/user/2', json={'available_days': 'mo,xx', 'available_from': 'morgen', 'available_note': 'x' * 121}, headers=ah)
    with app.app_context():
        u = User.query.get(2)
        check('Ungueltige Werte werden ignoriert (alte bleiben)', u.available_days == 'mo,sa,so' and u.available_from == date(2026, 11, 1)
              and u.available_note == 'abends und Wochenende', (u.available_days, u.available_from, u.available_note))
    anna.patch('/user/2', json={'available_days': '', 'available_from': ''}, headers=ah)
    with app.app_context():
        u = User.query.get(2)
        check('Leeren moeglich', u.available_days is None and u.available_from is None)
        u.available_days, u.available_from = 'sa,so', date(2026, 11, 1)
        db.session.commit()
    guest = app.test_client()
    check('Gast (Liste): Crew-Liste gar nicht lesbar (nur Angemeldete, 401)', guest.get('/people?per_page=60').status_code == 401)
    gp = guest.get('/user/2').json or {}
    check('Gast (Profil): keine Verfuegbarkeit', not gp.get('available_days'), gp.get('available_days'))
    lena, _ = client('user', 6)
    m = next((p for p in lena.get('/users?per_page=300').json if p.get('id') == 2), {})
    check('Mitglied sieht Verfuegbarkeit', m.get('available_days') == 'sa,so' and m.get('available_from', '').startswith('2026-11-01'), m.get('available_days'))
    with app.app_context():
        o = EquipmentOwner.query.filter(EquipmentOwner._password_hash.notlike('!no-login-%')).first()
        oid = o.id
    owner, oh = client('owner', oid)
    r = owner.patch(f'/equipment_owner/{oid}', json={'available_days': 'fr', 'available_from': '2026-12-01'}, headers=oh)
    with app.app_context():
        o = EquipmentOwner.query.get(oid)
        check('Anbieter-Konto speichert ebenso (gemeinsames Formular)', r.status_code in (200, 202) and o.available_days == 'fr'
              and o.available_from == date(2026, 12, 1), (r.status_code, o.available_days, o.available_from))
finally:
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
