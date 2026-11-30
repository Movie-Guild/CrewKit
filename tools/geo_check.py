#!/usr/bin/env python3
"""Kartenansicht: PLZ-Mittelpunkte (core/geo.py) und Koordinaten in GET /equipment. NUR LOKAL, ohne Netz (Nachschlagen
wird ersetzt); sichert die Datenbank und stellt sie wieder her.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/geo_check.py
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
from app import app, db
from core.geo import fill_missing
from models import Equipment, PostalGeo

results = []
def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))

try:
    with app.app_context():
        PostalGeo.query.delete()
        db.session.commit()
        calls = []
        def fake(plz):
            calls.append(plz)
            return None if plz.startswith('0') else (50.0 + int(plz[:2]) / 100, 7.0)
        n = fill_missing(limit=500, log=lambda *_: None, lookup=fake, pause=0)
        codes = {p for (p,) in db.session.query(Equipment.postal_code).filter(Equipment.is_active.is_(True)).distinct() if p and len(p) == 5 and p.isdigit()}
        check('Jede PLZ aktiver Anzeigen genau einmal nachgeschlagen', n == len(codes) == len(calls), (n, len(codes), len(calls)))
        calls.clear()
        check('Zweiter Lauf: nichts mehr nachzuschlagen (gespeichert)', fill_missing(log=lambda *_: None, lookup=fake, pause=0) == 0 and not calls)
        def broken(plz):
            raise OSError('kein Netz')
        PostalGeo.query.delete(); db.session.commit()
        check('Netz weg: bricht ab ohne Absturz, nichts gespeichert', fill_missing(log=lambda *_: None, lookup=broken, pause=0) == 0
              and PostalGeo.query.count() == 0)
        fill_missing(limit=500, log=lambda *_: None, lookup=fake, pause=0)
    items = app.test_client().get('/equipment?per_page=300').json
    with app.app_context():
        rows = {e.id: e for e in Equipment.query.all()}
    area = [i for i in items if i.get('map_lat') is not None and not i.get('map_precise')]
    precise = [i for i in items if i.get('map_precise')]
    check('Anzeigen ohne oeffentliche Adresse: nur PLZ-Bereich', area and all(i.get('map_mode') != 'pin' or rows[i['id']].latitude is None for i in area))
    check('Bereich = Mittelpunkt der PLZ (nicht die echte Lage)', all(abs(i['map_lat'] - (50.0 + int(i['postal_code'][:2]) / 100)) < 1e-9 for i in area), area[:1])
    check('Genaue Punkte nur bei oeffentlicher Adresse (map_mode pin)', all(i.get('map_mode') == 'pin' for i in precise))
    check('Nicht gefundene PLZ: keine Koordinaten', all(i.get('map_lat') is None for i in items if (i.get('postal_code') or '').startswith('0') and not i.get('map_precise')))
finally:
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
