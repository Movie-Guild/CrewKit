#!/usr/bin/env python3
"""CSRF-Sonde (Audit Runde 2, 29.10.2026): jede AENDERNDE Route (POST/PUT/PATCH/DELETE) mit gueltigem Login-Cookie, aber
(a) OHNE CSRF-Header und (b) mit FALSCHEM CSRF-Header; Vergleich mit (c) ganz ohne Cookie.
Verhaelt sich (a) oder (b) anders als (c), hat die Route das Cookie ohne CSRF-Pruefung ernst genommen = Luecke ("Angriff von einer
fremden Webseite aus"). Laeuft fuer eine Nutzerin und einen Admin. NUR LOKAL/CI, sichert die Datenbank und stellt sie wieder her.
Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/csrf_probe.py     Exit 1 bei Abweichung.
"""
import atexit
import os
import re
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
from flask_jwt_extended import create_access_token  # noqa: E402
from models import User  # noqa: E402

limiter.enabled = False
now = datetime.now(timezone.utc).timestamp()
with app.app_context():
    admin = User.query.filter_by(is_admin=True).first()
    admin_id, is_super = (admin.id, bool(getattr(admin, 'is_super_admin', False))) if admin else (None, False)
    tokens = {'Nutzerin': create_access_token(identity={'id': 2, 'role': 'user', 'is_super_admin': False},
                                              additional_claims={'session_start': now, 'mfa': True})}
    if admin_id:
        tokens['Admin'] = create_access_token(identity={'id': admin_id, 'role': 'admin', 'is_super_admin': is_super},
                                              additional_claims={'session_start': now, 'mfa': True})
SKIP = {'/logout', '/logout/others'}   # beenden die Sitzung, die die weiteren Aufrufe brauchen


def call(client, url, method, headers=None):
    try:
        return client.open(url, method=method, json={}, headers=headers or {}).status_code
    except Exception as exc:  # noqa: BLE001
        with app.app_context():
            db.session.rollback()
        return f'FEHLER:{type(exc).__name__}'


deviations, total = [], 0
for who, token in tokens.items():
    with_cookie = app.test_client()
    with_cookie.set_cookie('access_token_cookie', token)
    anonymous = app.test_client()
    for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
        if rule.rule in SKIP or (who == 'Nutzerin' and rule.rule.startswith('/admin')):
            continue
        url = re.sub(r'<(?:string:|path:)?\w+>', 'x', re.sub(r'<int:\w+>', '1', rule.rule))
        for method in sorted(m for m in rule.methods if m in ('POST', 'PUT', 'PATCH', 'DELETE')):
            total += 1
            without_csrf = call(with_cookie, url, method)
            wrong_csrf = call(with_cookie, url, method, {'X-CSRF-TOKEN': 'falsch'})
            no_cookie = call(anonymous, url, method)
            if without_csrf != no_cookie or wrong_csrf != no_cookie:
                deviations.append(f'{who:9} {method:6} {rule.rule:55} ohne CSRF={without_csrf} falsch={wrong_csrf} ohne Cookie={no_cookie}')
print(f'CSRF-Sonde: {total} Routen-Methoden geprueft ({", ".join(tokens)})')
for line in deviations:
    print('  ABWEICHUNG ' + line)
print('Ergebnis: ' + ('keine Luecke' if not deviations else f'{len(deviations)} Abweichungen -- Route nimmt das Cookie ohne gueltigen CSRF-Header ernst'))
sys.exit(1 if deviations else 0)
