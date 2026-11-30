#!/usr/bin/env python3
"""Randfall-Sonde (4.11.2026): beschiesst JEDE Route mit "boesen" Werten und meldet jeden Serverfehler (500 / nicht abgefangene Ausnahme).
Ergaenzt write_probe.py (fremde Nummern, Inhalt `{}`/Liste/Zahl): hier geht es um die FELDER im Inhalt und in der Abfrage.

Was geschickt wird (je Route und Methode):
  - Nummern in der Adresse: eine echte, 0, riesig (2**63, 2**70 -- SQLite meldet "int too large"), nicht numerisch (-> 404 von Flask)
  - kaputte Anfragen: JSON-Kopf mit kaputtem/leerem Inhalt, falscher Inhaltstyp (Text, Formular, XML, Multipart ohne Teile), gar kein Inhalt
  - Inhalt (POST/PATCH/PUT/DELETE): alle bekannten Feldnamen des Moduls gleichzeitig mit demselben boesen Wert (None, "", riesige Zahl, -1, 1.5, Liste,
    Objekt, 5 000 Zeichen, Steuerzeichen, Emoji, RTL-Zeichen, SQL-/HTML-Text, unmoegliche Daten, True ...), dazu die ersten 10 Feldnamen einzeln
    (alle Werte) und die weiteren bis 80 einzeln mit den gefaehrlichsten (wahre Liste/Objekt, riesige Zahl) -- 6.11.2026
  - Abfrage (GET): bekannte Parameternamen (page, limit, q, lat, radius, sort ...) mit denselben Werten
  - Rollen: Gast, Nutzerin, Anbieter, Admin (Admin-Routen nur mit Admin)
Feldnamen holt die Sonde per AST aus den Modulen der Routen (`x.get('feld')`, `x['feld']`) -- keine Liste von Hand, neue Routen sind sofort dabei.
Das Netz ist gesperrt (socket): Dienste wie Geocoder/DNS muessen sauber ausfallen, nicht abstuerzen.
Gemeldet wird je (Route, Methode, Fehlerart) EINMAL mit einem Beispiel. Exit 1, sobald es einen Serverfehler gibt.
Die Datenbank wird vor jeder Route aus der Sicherung zurueckgesetzt (zerstoererische Routen stoeren die naechsten nicht) und am Ende wiederhergestellt.
NUR LOKAL. Aufruf (im Ordner EquipMe/server/):  ./venv311/bin/python ../tools/fuzz_probe.py [--schnell]
  --schnell: weniger Werte (fuer einen Probelauf).
"""
import ast
import atexit
import logging
import glob
import os
import re
import socket
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timezone

sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db'):
    sys.exit('Nur lokal im Ordner EquipMe/server/ ausfuehren.')
FAST = '--schnell' in sys.argv
_backup_path = os.path.join(tempfile.mkdtemp(), 'app_backup.db')
with sqlite3.connect('instance/app.db') as _src, sqlite3.connect(_backup_path) as _bak:
    _src.backup(_bak)


def _restore_file():
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)


def _restore():
    _restore_file()
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')


atexit.register(_restore)


# Netz sperren: nichts darf nach aussen gehen (Geocoder, DNS, Mail, Stripe ...); der Code muss das ueberleben
def _no_network(*args, **kwargs):
    raise OSError('Netz gesperrt (fuzz_probe)')


socket.getaddrinfo = _no_network
socket.create_connection = _no_network

from app import app, db  # noqa: E402
from config import limiter  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from models import User  # noqa: E402

limiter.enabled = False
logging.disable(logging.CRITICAL)   # erwartete Ablehnungen (400) schreiben sonst Tausende Zeilen Protokoll
now_ts = datetime.now(timezone.utc).timestamp()
SKIP_PATHS = {'/logout', '/logout/others', '/csp-report'}   # beenden die Sitzung / schreiben nur Protokoll
SLOW_SECONDS = 2.0
BIG_BYTES = 3_000_000

# ---- Feldnamen je Modul per AST ----
_names_by_module = {}


def module_names(path):
    if path in _names_by_module:
        return _names_by_module[path]
    names = set()
    try:
        tree = ast.parse(open(path, encoding='utf-8').read())
    except (OSError, SyntaxError):
        tree = None
    if tree:
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in ('get', 'pop') and node.args \
                    and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
                names.add(node.args[0].value)
            elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                names.add(node.slice.value)
    names = {n for n in names if re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,40}', n)}
    _names_by_module[path] = sorted(names)
    return _names_by_module[path]


COMMON = ['id', 'name', 'title', 'description', 'text', 'content', 'message', 'email', 'password', 'phone', 'address', 'city', 'postal_code',
          'date', 'start_date', 'end_date', 'rental_start_date', 'rental_end_date', 'quantity', 'price', 'amount', 'status', 'type', 'kind',
          'url', 'user_id', 'owner_id', 'equipment_id', 'project_id', 'agreement_id', 'thread_id', 'page', 'limit', 'offset', 'q', 'query',
          'sort', 'lat', 'lng', 'radius', 'category', 'tags', 'skills', 'filters', 'photos', 'checklist', 'notes', 'reason', 'token', 'code',
          'action', 'role', 'department', 'permission_level', 'visibility', 'privacy']

NASTY = [None, '', ' ', 0, -1, 2 ** 31, 2 ** 63, 10 ** 30, 1.5, True, False, [], {}, [1, 2, 3], [None], {'a': {'b': {'c': 1}}}, 'x' * 5000,
         '\u0000', 'a\r\nb\tc', '<script>alert(1)</script>', "' OR '1'='1' --", '../../etc/passwd', '\U0001F600' * 40, '‮evil', '2026-02-30',
         '0000-01-01', '9999-12-31', 'null', 'NaN', 'a@b', '%s%s%s%n', '{{7*7}}', 'ä' * 300, '-1', '1e999', '٣',
         # Sonderziffern (F198): isdigit()/\\d sind auch bei Hochzahlen, arabischen und Vollbreite-Ziffern wahr, int()/compare_digest vertragen sie nicht
         '\u00b2', '1\u00b23', '\uff11\uff12\uff13\uff14\uff15\uff16', '\u0663' * 6, '9' * 5000]
if FAST:
    NASTY = [None, '', -1, 2 ** 63, 10 ** 30, 1.5, [], {}, 'x' * 5000, '\u0000', '2026-02-30', "' OR '1'='1' --", '\u00b2']
# [1] und {'a': 1} sind WAHR und nicht hashbar: sie kommen an `if feld`-Pruefungen vorbei und stuerzen dann in set()/dict-Nachschlagen/person_keys (TypeError).
# Leer ([] / {}) ist falsch und wird vorher abgefangen -- deshalb reichten die alten Werte nicht (Feld-Sonde fand 5 solche Abstuerze, 6.11.2026).
SINGLE = [None, 10 ** 30, -1, [], {}, [1], {'a': 1}, 'x' * 5000, True, '2026-02-30', 1.5, '\u0000']
SINGLE_MORE = [[1], {'a': 1}, 10 ** 30]   # fuer alle weiteren Felder des Moduls (nach den ersten 10): nur die gefaehrlichsten Werte
if FAST:
    SINGLE = [None, 10 ** 30, [], [1], 'x' * 5000]
    SINGLE_MORE = [[1]]

PATH_IDS = [1, 3, 0, 2 ** 63, 2 ** 70]
if FAST:
    PATH_IDS = [1, 2 ** 63]

# ---- Rollen ----
with app.app_context():
    admin = User.query.filter_by(is_admin=True).first()
    admin_id, admin_super = (admin.id, bool(getattr(admin, 'is_super_admin', False))) if admin else (None, False)


def make_client(kind, pid=None, super_admin=False):
    c = app.test_client()
    headers = {}
    if kind:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': super_admin},
                                      additional_claims={'session_start': now_ts, 'mfa': True})
            headers = {'X-CSRF-TOKEN': get_csrf_token(tok)}
        c.set_cookie('access_token_cookie', tok)
    return c, headers


ROLES = {'gast': make_client(None), 'nutzerin': make_client('user', 2), 'anbieter': make_client('owner', 1)}
if admin_id:
    ROLES['admin'] = make_client('admin', admin_id, admin_super)

findings = {}     # (methode, regel, art) -> (anzahl, beispiel)
slow = {}
calls = 0


def reset_db():
    with app.app_context():
        db.session.remove()
        db.engine.dispose()
    _restore_file()


def record(kind, method, rule, role, what, sample):
    key = (method, rule, kind, what)
    count, first = findings.get(key, (0, None))
    findings[key] = (count + 1, first or f'{role}: {sample}'[:230])


def fire(client, headers, method, url, rule, role, **kw):
    global calls
    calls += 1
    started = time.time()
    try:
        response = client.open(url, method=method, headers=headers, **kw)
    except Exception as exc:  # noqa: BLE001
        with app.app_context():
            db.session.rollback()
        text = str(exc).replace('\n', ' ')[:110]
        record('AUSNAHME', method, rule, role, type(exc).__name__, f'{url} {text}')
        return
    took = time.time() - started
    if response.status_code == 500:   # 502/503/504 sind Absicht (Dienst nicht erreichbar, z. B. Ortssuche bei gesperrtem Netz)
        record('500', method, rule, role, str(response.status_code), f'{url} {response.get_data(as_text=True)[:90]!r}')
    if took > SLOW_SECONDS:
        slow[(method, rule)] = max(slow.get((method, rule), 0), took)
    if len(response.get_data()) > BIG_BYTES:
        record('GROSS', method, rule, role, f'{len(response.get_data()) // 1000} KB', url)


rules = [r for r in sorted(app.url_map.iter_rules(), key=lambda r: r.rule) if r.endpoint != 'static' and r.rule not in SKIP_PATHS]
started_all = time.time()
for rule in rules:
    view = app.view_functions.get(rule.endpoint)
    module = getattr(getattr(view, 'view_class', None), '__module__', None) or getattr(view, '__module__', '')
    path = os.path.join('.', *module.split('.')) + '.py'
    fields = module_names(path)
    keys = sorted(set(fields) | set(COMMON))[:120]
    single_keys = [k for k in (fields or COMMON)][:10]
    more_keys = [k for k in (fields or COMMON)][10:80]
    is_admin_rule = rule.rule.startswith('/admin')
    roles = ['admin'] if is_admin_rule else ['nutzerin', 'anbieter', 'gast']
    if is_admin_rule and 'admin' not in ROLES:
        continue
    ids = PATH_IDS if '<' in rule.rule else [None]
    reset_db()
    for method in sorted(m for m in rule.methods if m in ('GET', 'POST', 'PATCH', 'PUT', 'DELETE')):
        for role in roles:
            client, headers = ROLES[role]
            heavy = role == 'nutzerin' or is_admin_rule     # volle Werteliste nur fuer eine Rolle, die anderen: wenige Werte
            for pid in ids:
                url = re.sub(r'<(?:int:)?\w+>', str(pid), rule.rule) if pid is not None else rule.rule
                url = re.sub(r'<(?:string:|path:)?\w+>', 'x', url)
                if method == 'GET':
                    values = NASTY if heavy else NASTY[:6]
                    for value in values:
                        q = {k: value for k in ('page', 'limit', 'offset', 'q', 'query', 'sort', 'lat', 'lng', 'radius', 'category', 'type', 'from', 'to',
                                                'start', 'end', 'min_price', 'max_price', 'city', 'status', 'token', 'order', 'tag', 'id') + tuple(fields[:15])}
                        q = {k: (value if isinstance(value, str) else str(value)) for k, value in q.items() if value is not None}
                        fire(client, headers, method, url, rule.rule, role, query_string=q)
                    continue
                values = NASTY if heavy else NASTY[:8]
                for value in values:
                    fire(client, headers, method, url, rule.rule, role, json={k: value for k in keys})
                if heavy:
                    for key in single_keys:
                        for value in SINGLE:
                            fire(client, headers, method, url, rule.rule, role, json={key: value})
                    for key in more_keys:
                        for value in SINGLE_MORE:
                            fire(client, headers, method, url, rule.rule, role, json={key: value})
                # Inhalt, der kein Objekt ist (write_probe prueft das fuer Anna; hier fuer jede Rolle)
                for odd in ([1, 2], 7, 'text', None):
                    fire(client, headers, method, url, rule.rule, role, json=odd)
                # Kaputte oder falsch beschriftete Anfrage (Skript-Fehler, Proxy, Angreifer): kein JSON trotz JSON-Kopf, falscher Inhaltstyp, leerer Inhalt
                if pid in (None, PATH_IDS[0]):
                    for ctype, raw in (('application/json', '{'), ('application/json', ''), ('application/json', 'null'), ('application/json', '\x00\xff'),
                                       ('text/plain', 'hallo'), ('application/x-www-form-urlencoded', 'a=1&b=2&b=3'), ('multipart/form-data; boundary=x', 'junk'),
                                       ('application/xml', '<a/>'), (None, None)):
                        extra = {'data': raw, 'content_type': ctype} if ctype else {}
                        fire(client, headers, method, url, rule.rule, role, **extra)

elapsed = time.time() - started_all
reset_db()
print(f'{calls} Aufrufe in {elapsed:.0f} s, {len(rules)} Routen, Rollen: {", ".join(ROLES)}.')
if slow:
    print(f'\n{len(slow)} langsame Antworten (> {SLOW_SECONDS:.0f} s) -- Kandidaten fuer teure Abfragen:')
    for (method, rule), t in sorted(slow.items(), key=lambda kv: -kv[1])[:15]:
        print(f'  {t:5.1f} s  {method:6} {rule}')
errors = {k: v for k, v in findings.items()}
if errors:
    print(f'\n{len(errors)} Fehlerarten:')
    for (method, rule, kind, what), (count, sample) in sorted(errors.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        print(f'  {kind:8} {method:6} {rule:52} {what:30} x{count}\n           {sample}')
    sys.exit(1)
print('\nKeine Serverfehler.')
