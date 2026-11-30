#!/usr/bin/env python3
"""Offenlegungs-Sonde (Audit Runde 2, 29.10.2026): ruft JEDE lesende Route als Gast und als angemeldete Nutzerin auf und
prueft die JSON-Antworten auf zwei Dinge, die nie nach aussen duerfen:

 1. Schluessel mit heiklem Namen (Token, Hash, Passwort, Sperre, Grund, Geburtsdatum, Zahlung ...) mit nicht-leerem Wert, die
    NICHT auf der Liste unten stehen. Ein NEUES Feld mit heiklem Namen schlaegt also sofort an -- man muss bewusst entscheiden,
    ob es nach aussen darf (dann auf die Liste, mit Begruendung) oder nicht (dann in core/privacy.py sperren).
 2. Werte, die wie Geheimnisse aussehen: Passwort-Hash, Fernet-Chiffretext ("gAAAA..."), JWT ("eyJ...").

Zusaetzlich: jede /admin-Route muss fuer Gast und normale Nutzerin gesperrt sein (nie 200).
Ergaenzt die Lecksonde (leak_probe.py): die sucht bekannte Testwerte, diese hier sucht unbekannte neue Felder.

NUR LOKAL/CI. Sichert die Datenbank vorher und stellt sie danach wieder her.
Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/exposure_probe.py [--list]
  --list  zeigt zusaetzlich alle gefundenen heiklen Schluessel mit allen Routen (zum Pflegen der Listen)
Exit 1 bei Fund.
"""
import atexit
import collections
import json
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
SUSPICIOUS_KEY = re.compile(
    r'token|secret|hash|password|invite|ical|stripe|consent|reason|note\b|_ip\b|ip_|moderation|session|totp|verif|deletion|'
    r'anonym|ban|lock|restrict|internal|admin|private|snapshot|evidence|plan_|license|domain|application|birth|iban|payment|'
    r'deposit|insur', re.I)
SECRET_VALUE = {
    'Passwort-Hash': re.compile(r'\$2[aby]\$\d\d\$|(?:pbkdf2|scrypt|argon2)[:$]'),
    'Fernet-Chiffretext': re.compile(r'gAAAA[A-Za-z0-9_-]{20,}'),
    'JWT': re.compile(r'eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.'),
}

# Heiklerer Name, aber oeffentlich gewollt -- fuer Gast UND Angemeldete (Grund dahinter)
HARMLESS = {
    'blocked_dates': 'Sperrtage im Kalender einer Anzeige/eines Anbieters (Buchungskalender, absichtlich sichtbar)',
    'has_liability_insurance': 'Haftpflicht-Haken im Profil (freiwillige Angabe der Person)',
    'invited_at': 'Zeitpunkt einer Projekt-Einladung (Projektseite; Gaeste sehen nur oeffentliche Projekte)',
    'reason': 'Begruendung "warum aehnlich" bei Aehnlichen Anzeigen (Standard-Texte)',
    'verification': 'Verifizierungs-Abzeichen eines Anbieters (Stufe)',
    'verified': 'Verifizierungs-Haken eines Anbieters',
}
# Nur fuer Angemeldete, Gast nie. Form: Schluessel -> (Art, erlaubte Routen oder None, Begruendung)
#   Art "Datensatz": der Eintrag, der das Feld traegt, muss die angemeldete Person selbst sein (Nummer + Vorname stimmen)
#   Art "Block": Angabe zur eigenen Rolle im Projekt -- nur an den genannten Routen
OWN_DATA = {
    'date_of_birth': ('Datensatz', None, 'eigenes Geburtsdatum (Profil bearbeiten)'),
    'email_hash': ('Datensatz', None, 'eigener Schluessel-Hash der E-Mail (keine Rueckrechnung moeglich)'),
    'email_verified_at': ('Datensatz', None, 'eigener Zeitpunkt der E-Mail-Bestaetigung (Sitzung); bei Dritten entfernt (PERSON_PRIVATE_FIELDS) -- seit 6.11. ist Lena bestaetigt'),
    'deletion_warned_at': ('Datensatz', None, 'eigener Zeitpunkt der Warn-Mail vor der Loeschung (F197); bei Dritten entfernt (PERSON_PRIVATE_FIELDS)'),
    'membership_id': ('Block', {'/my/projects', '/project/<int:id>', '/projects'}, 'eigene Mitgliedschaft im Projekt (Block "Meine Rolle")'),
    'membership_status': ('Block', {'/my/projects', '/project/<int:id>', '/projects'}, 'eigener Status der Mitgliedschaft'),
}
SKIP_PREFIX = ('/static', '/uploads')
IDS = [1, 2, 3, 4, 5, 6, 7, 9]


def client(pid=None):
    c = app.test_client()
    if pid:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': 'user', 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        c.set_cookie('access_token_cookie', tok)
    return c


VIEWERS = {'Gast': client(), 'Lena': client(6)}
VIEWER_ID = {'Gast': None, 'Lena': 6}
with app.app_context():
    VIEWER_NAME = {'Lena': db.session.get(User, 6).firstName}
found = collections.defaultdict(lambda: [0, set()])   # (Betrachter, Schluessel) -> [Anzahl, Routen]
foreign_holders = set()                               # (Betrachter, Schluessel, Route, Datensatz-Nr.): fremder Datensatz mit Eigen-Feld
secret_hits = []                                      # (Betrachter, Route, Art)


def walk(node, rule, viewer):
    if isinstance(node, dict):
        for key, value in node.items():
            if SUSPICIOUS_KEY.search(str(key)) and value not in (None, '', [], {}, False, 0):
                entry = found[(viewer, str(key))]
                entry[0] += 1
                entry[1].add(rule)
                own = OWN_DATA.get(key)
                if own and own[0] == 'Datensatz' and viewer != 'Gast' and not (
                        node.get('id') == VIEWER_ID[viewer] and node.get('_type') in (None, 'user')
                        and node.get('firstName') == VIEWER_NAME[viewer]):
                    foreign_holders.add((viewer, str(key), rule, f"{node.get('_type') or 'user'}:{node.get('id')}"))
            walk(value, rule, viewer)
    elif isinstance(node, list):
        for item in node[:60]:
            walk(item, rule, viewer)
    elif isinstance(node, str):
        for kind, pattern in SECRET_VALUE.items():
            if pattern.search(node):
                secret_hits.append((viewer, rule, kind))


calls, admin_open, errors = 0, [], []
for rule in sorted(app.url_map.iter_rules(), key=lambda r: r.rule):
    if 'GET' not in rule.methods or rule.rule.startswith(SKIP_PREFIX):
        continue
    targets = [rule.rule] if '<' not in rule.rule else [re.sub(r'<int:\w+>', str(i), rule.rule) for i in IDS if '<int:' in rule.rule]
    is_admin = rule.rule.startswith('/admin')
    for url in targets:
        url = re.sub(r'<(?:string:|path:)?\w+>', 'x', url)
        for viewer, c in VIEWERS.items():
            calls += 1
            try:
                r = c.get(url)
            except Exception as exc:  # noqa: BLE001  (wie live: unbehandelter Fehler = 500)
                errors.append(f'{viewer} {url} -> {type(exc).__name__}')
                with app.app_context():
                    db.session.rollback()
                continue
            if is_admin:
                if r.status_code == 200:
                    admin_open.append(f'{viewer} {url}')
                continue
            if r.status_code == 200 and r.mimetype == 'application/json':
                try:
                    walk(json.loads(r.get_data(as_text=True)), rule.rule, viewer)
                except ValueError:
                    pass

problems = []
for (viewer, key), (count, routes) in sorted(found.items()):
    if key in HARMLESS:
        continue
    if key in OWN_DATA:
        kind, allowed_routes, _why = OWN_DATA[key]
        if viewer == 'Gast':
            problems.append(f'{viewer:5} Feld "{key}" ({count}x) fuer Gaeste sichtbar, z. B. {sorted(routes)[0]} -- gehoert nur der Person selbst')
        elif kind == 'Block' and not routes <= allowed_routes:
            problems.append(f'{viewer:5} Feld "{key}" ({count}x) an Stelle(n) {sorted(routes - allowed_routes)[:4]} -- erlaubt nur an {sorted(allowed_routes)}')
        continue
    problems.append(f'{viewer:5} NEUES heikles Feld "{key}" ({count}x), z. B. {sorted(routes)[0]} -- nach aussen erlaubt? '
                    f'Dann in tools/exposure_probe.py mit Begruendung eintragen, sonst in core/privacy.py sperren')
for viewer, key, rule, holder in sorted(foreign_holders):
    problems.append(f'{viewer:5} Feld "{key}" im Datensatz {holder} (nicht die eigene Person) in Antwort von {rule}')
for viewer, rule, kind in sorted(set(secret_hits)):
    problems.append(f'{viewer:5} Wert wie {kind} in Antwort von {rule}')
for line in admin_open:
    problems.append(f'Admin-Route offen (200) fuer {line}')

print(f'Offenlegungs-Sonde: {calls} Aufrufe ({", ".join(VIEWERS)}), {len(found)} heikle Schluessel-Treffer, '
      f'{len(errors)} Fehler-Antworten (500)')
if '--list' in sys.argv:
    for (viewer, key), (count, routes) in sorted(found.items()):
        tag = 'harmlos' if key in HARMLESS else ('eigene Daten' if key in OWN_DATA else 'UNBEKANNT')
        print(f'  {viewer:5} {key:28} {count:4}x  {tag:12} {sorted(routes)[:3]}')
for line in errors[:10]:
    print('  FEHLER ' + line)
for line in problems:
    print('  FUND   ' + line)
ok = not problems and not errors
print('Ergebnis: ' + ('keine Offenlegung gefunden' if ok else f'{len(problems)} Funde, {len(errors)} Fehler-Antworten'))
sys.exit(0 if ok else 1)
