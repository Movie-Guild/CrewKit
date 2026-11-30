#!/usr/bin/env python3
"""NULL-Sonde "Altbestand" (4.11.2026): setzt in je zwei Zeilen JEDER Tabelle (Nummer 3 und 4) alle Spalten, die leer sein duerfen, auf NULL --
auch Verweise auf andere Zeilen (verwaiste Zeilen entstehen durch Aufbewahrung/Loeschen: Bewertung, Vorschaden, Meldung werden nur "entkoppelt").
Danach werden alle lesenden Routen (GET) mit den Nummern 1-5 aufgerufen (als Gast, Nutzerin, Anbieter, Admin und als Nutzer/Anbieter MIT leeren
Feldern) und alle Nachtjobs gestartet. Jeder Serverfehler ist ein Fall, in dem eine alte Zeile (Spalte spaeter ergaenzt, Wert nie gesetzt) eine
Seite oder einen Nachtjob zum Absturz bringt. Das Netz ist gesperrt.
Gemeldet wird je (Route, Fehlerart) einmal. Exit 1 bei Fehlern. NUR LOKAL; Datenbank wird vorher gesichert und am Ende wiederhergestellt.
Aufruf (im Ordner EquipMe/server/):  ./venv311/bin/python ../tools/null_probe.py
"""
import atexit
import logging
import os
import re
import socket
import sqlite3
import sys
import tempfile
from datetime import datetime, timezone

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


def _no_network(*args, **kwargs):
    raise OSError('Netz gesperrt (null_probe)')


socket.getaddrinfo = _no_network
socket.create_connection = _no_network

import sqlalchemy as sa  # noqa: E402
from app import app, db  # noqa: E402
from config import limiter  # noqa: E402
from flask_jwt_extended import create_access_token  # noqa: E402
from models import User  # noqa: E402

limiter.enabled = False
logging.disable(logging.CRITICAL)   # erwartete Ablehnungen (400) schreiben sonst Tausende Zeilen Protokoll
NULL_IDS = (3, 4)
PATH_IDS = (1, 2, 3, 4, 5)
SKIP_PATHS = {'/logout', '/logout/others', '/csp-report'}

# ---- NULL setzen ----
nulled = {}
with sqlite3.connect('instance/app.db') as raw:
    for table in db.metadata.sorted_tables:
        pk = list(table.primary_key.columns)
        if len(pk) != 1 or not isinstance(pk[0].type, sa.Integer):
            continue
        cols = [c.name for c in table.columns if c.nullable and not c.primary_key]
        if not cols:
            continue
        assigns = ', '.join(f'"{c}" = NULL' for c in cols)
        try:
            n = raw.execute(f'UPDATE "{table.name}" SET {assigns} WHERE "{pk[0].name}" IN ({",".join(map(str, NULL_IDS))})').rowcount
        except sqlite3.DatabaseError as exc:
            print(f'  (Tabelle {table.name} uebersprungen: {exc})')
            continue
        if n:
            nulled[table.name] = (n, len(cols))
print(f'{len(nulled)} Tabellen mit leer gesetzten Zeilen ({sum(n for n, _ in nulled.values())} Zeilen).')

now_ts = datetime.now(timezone.utc).timestamp()
with app.app_context():
    admin = User.query.filter_by(is_admin=True).first()
    admin_id = admin.id if admin else None


def make_client(kind, pid=None):
    c = app.test_client()
    if kind:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                      additional_claims={'session_start': now_ts, 'mfa': True})
        c.set_cookie('access_token_cookie', tok)
    return c


ROLES = {'gast': make_client(None), 'nutzerin': make_client('user', 2), 'anbieter': make_client('owner', 1),
         'nutzer_leer': make_client('user', 3), 'anbieter_leer': make_client('owner', 3)}
if admin_id:
    ROLES['admin'] = make_client('admin', admin_id)

findings = {}
calls = 0


def record(where, role, exc_name, message):
    key = (where, exc_name, message[:90])
    count, first = findings.get(key, (0, role))
    findings[key] = (count + 1, first)


for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
    if rule.endpoint == 'static' or rule.rule in SKIP_PATHS or 'GET' not in rule.methods:
        continue
    ids = PATH_IDS if '<' in rule.rule else (None,)
    for role, client in ROLES.items():
        if rule.rule.startswith('/admin') and role != 'admin':
            continue
        for pid in ids:
            url = re.sub(r'<(?:int:)?\w+>', str(pid), rule.rule) if pid is not None else rule.rule
            url = re.sub(r'<(?:string:|path:)?\w+>', 'x', url)
            calls += 1
            try:
                r = client.get(url)
            except Exception as exc:  # noqa: BLE001
                with app.app_context():
                    db.session.rollback()
                record(f'GET {rule.rule}', f'{role} ({url})', type(exc).__name__, str(exc).replace('\n', ' '))
                continue
            if r.status_code == 500:
                record(f'GET {rule.rule}', f'{role} ({url})', str(r.status_code), r.get_data(as_text=True)[:90].replace('\n', ' '))

# ---- Nachtjobs ----
import core.maintenance as maint  # noqa: E402

jobs = [('run_all_maintenance (Schritte einzeln)', None), ('handover_reminders', maint.handover_reminders),
        ('analytics_create_daily_snapshot', maint.analytics_create_daily_snapshot), ('analytics_cleanup_old_events', maint.analytics_cleanup_old_events),
        ('check_expiring_deposit_holds', maint.check_expiring_deposit_holds), ('recalculate_regional_rankings', maint.recalculate_regional_rankings),
        ('refresh_traveling_badges', maint.refresh_traveling_badges), ('sync_calendar_imports', maint.sync_calendar_imports),
        ('check_org_domains', maint.check_org_domains), ('geo_fill', maint.geo_fill)]
failed_steps = []
for name, fn in jobs:
    calls += 1
    try:
        if fn is None:
            failed_steps = maint.run_all_maintenance()
        else:
            fn()
    except Exception as exc:  # noqa: BLE001
        with app.app_context():
            db.session.rollback()
        record(f'Nachtjob {name}', 'Job', type(exc).__name__, str(exc).replace('\n', ' '))
for step in failed_steps:
    record(f'Nachtjob-Schritt {step}', 'run_all_maintenance', 'Schritt fehlgeschlagen', '(Einzelheiten im Protokoll oben)')

print(f'{calls} Aufrufe, Rollen: {", ".join(ROLES)}.')
if findings:
    print(f'\n{len(findings)} Fehlerarten (leere Altbestands-Zeilen bringen das zum Absturz):')
    for (where, exc_name, msg), (count, role) in sorted(findings.items()):
        print(f'  {where:58} {exc_name:22} x{count}   {role}\n      {msg}')
    sys.exit(1)
print('\nKeine Abstuerze durch leere Altbestands-Felder.')
