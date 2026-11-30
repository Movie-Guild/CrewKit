#!/usr/bin/env python3
"""Galerie "Mit CrewKit gedreht" (GET /projects/gallery). NUR LOKAL; sichert die Datenbank und stellt sie wieder her.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/gallery_check.py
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
from flask_jwt_extended import create_access_token
from models import Project

results = []
def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))

def ids(c):
    r = c.get('/projects/gallery')
    return r.status_code, {f['id']: f for f in (r.json or [])}

try:
    with app.app_context():
        ps = Project.query.order_by(Project.id).limit(4).all()
        assert len(ps) == 4
        good, hidden, running, bad = ps
        for p in ps:
            p.status, p.is_published, p.privacy = 'completed', True, 'public'
            p.result_video_url = 'https://vimeo.com/123'
        hidden.is_published = False
        running.status = 'active'
        db.session.flush()   # sonst ueberschreibt das spaetere Schreiben der ORM-Aenderungen den Roh-Wert
        db.session.execute(db.text("UPDATE projects SET result_video_url='javascript:alert(1)' WHERE id=:i"), {'i': bad.id})
        db.session.commit()
        gid, hid, rid, bid = good.id, hidden.id, running.id, bad.id
        member = next((m for m in good.members if m.user_id and (m.status or 'active') == 'active'), None)
        tok = create_access_token(identity={'id': member.user_id if member else 2, 'role': 'user', 'is_super_admin': False},
                                  additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
    guest = app.test_client()
    code, g = ids(guest)
    check('Galerie ohne Login -> 200', code == 200)
    check('Abgeschlossen + veroeffentlicht + Link -> sichtbar', gid in g, list(g))
    check('Versteckt -> nicht sichtbar', hid not in g)
    check('Noch nicht abgeschlossen -> nicht sichtbar', rid not in g)
    check('Kein http(s)-Link -> nicht sichtbar', bid not in g)
    check('Link-Ziel genannt (Host)', g.get(gid, {}).get('video_host') == 'vimeo.com', g.get(gid))
    if member and g.get(gid, {}).get('credits'):
        names = [c['name'] for c in g[gid]['credits']]
        check('Gast sieht keine echten Namen', all(n is None or 'CrewKit-Mitglied' in n for n in names), names)
        user = app.test_client(); user.set_cookie('access_token_cookie', tok)
        _, u = ids(user)
        check('Eingeloggt: echte Namen', any(n and 'CrewKit-Mitglied' not in n for n in [c['name'] for c in u[gid]['credits']]), u[gid]['credits'])
finally:
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
