#!/usr/bin/env python3
"""Personen-Liste GET /people (Suche, Filter, Seiten auf dem Server, 2026-10-29, GESAMTPRUEFUNG F35) und Nachnamen-Regel
fuer Gaeste in allen Listen (F123: volle Nachnamen gingen ueber /users und /equipment_owners an Gaeste).

NUR LOKAL. Anna = Nutzerin 2 (Anbieter-Konto 4), Lena = Nutzerin 6, Kira = Nutzer 7. Sichert die Datenbank vorher und stellt
sie danach wieder her. Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/people_check.py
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
_backup = os.path.join(tempfile.mkdtemp(), 'app_backup.db')
with sqlite3.connect('instance/app.db') as _src, sqlite3.connect(_backup) as _bak:
    _src.backup(_bak)


def _restore():
    with sqlite3.connect(_backup) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')


atexit.register(_restore)

from app import app  # noqa: E402
from config import db, limiter  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from models import User  # noqa: E402

limiter.enabled = False
results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def client(kind=None, pid=None):
    c = app.test_client()
    if kind:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        c.set_cookie('access_token_cookie', tok)
    return c


guest, lena = client(), client('user', 6)


def people(c, query=''):
    r = c.get('/people' + query)
    return r.json if r.status_code == 200 else {'status': r.status_code}


print('\n== Crew-Liste nur fuer Angemeldete (Entscheidung Gruender 29.10., F132); Nachnamen fuer Gaeste nur als Initial (F123) ==')
for path in ('/users?per_page=300', '/equipment_owners?per_page=300', '/people?per_page=60', '/people?q=anna', '/people?day=2026-11-07'):
    check(f'Gast {path.split("?")[0]}: nur mit Login (401)', guest.get(path).status_code == 401, guest.get(path).status_code)
check('… mit verstaendlicher Meldung', 'angemeldete' in ((guest.get('/people').json or {}).get('error') or ''), guest.get('/people').json)
rows = guest.get('/equipment?per_page=300').json
rows = rows if isinstance(rows, list) else (rows or {}).get('items', [])
owner_names = {((e.get('owner') or {}).get('firstName'), (e.get('owner') or {}).get('lastName')) for e in rows
               if e.get('owner') and not e.get('is_community_owned')}
full = [n for n in owner_names if isinstance(n[1], str) and len(n[1].strip()) > 1 and not n[1].endswith('.')]
check('Gast: Anbieter in der Anzeigen-Liste nur mit Initial', owner_names and not full, full[:5])
check('Gast: Anbieter ohne Anmelde-Zeitpunkt (F132)', not any((e.get('owner') or {}).get('last_login_at') or (e.get('owner') or {}).get('created_at') for e in rows))
rows = guest.get('/equipment?listing_type=location&per_page=50').json
rows = rows if isinstance(rows, list) else (rows or {}).get('items', [])
community = {((e.get('owner') or {}).get('firstName'), (e.get('owner') or {}).get('lastName')) for e in rows if e.get('is_community_owned')}
check('System-Konto „CrewKit Community“ bleibt ausgeschrieben', not community or community == {('CrewKit', 'Community')}, community)
with app.app_context():   # Kira war seit 200 Tagen nicht da, Lena gerade eben -- und alle anderen auch: wer sich nie angemeldet hat, zaehlt ab dem Tag der Bestaetigung
    # (F206), und eine alte Bestaetigung in der Test-Datenbank machte ihn mit der Zeit "inaktiv" (die Reihe liefe in Monaten rot)
    for person in User.query.filter(User.id != 7).all():
        person.last_login_at = datetime.utcnow()
    db.session.get(User, 7).last_login_at = datetime.utcnow() - timedelta(days=200)
    db.session.commit()
rows_l = (lena.get('/people?per_page=60').json or {}).get('items', [])
others = [p for p in rows_l if not (p.get('_type') == 'user' and p.get('id') == 6)]
check('Angemeldet: keine Zeitpunkte anderer Personen (F132)', others and not any('last_login_at' in p or 'created_at' in p for p in others),
      [(p.get('id'), p.get('last_login_at'), p.get('created_at')) for p in others[:2]])
Kira_row = next((p for p in rows_l if p.get('_type') == 'user' and p.get('id') == 7), {})
check('… nur die Ja/Nein-Angabe "inaktiv": Kira (200 Tage) ja', Kira_row.get('is_inactive') is True, Kira_row.get('is_inactive'))
check('… und wer aktiv ist: nein', all(p.get('is_inactive') is False for p in others if p.get('id') != 7 and p.get('_type') == 'user' and 'is_inactive' in p))
names = {(p['firstName'], p['lastName']) for p in lena.get('/users?per_page=300').json or []}
check('Angemeldet: volle Nachnamen wie bisher', ('Anna', 'Beispiel') in names, sorted(names)[:5])

print('\n== GET /people: Suche nur auf dem, was der Betrachter sieht ==')
d = people(lena)
check('Antwort mit items, total, page, per_page, skills', all(k in d for k in ('items', 'total', 'page', 'per_page', 'skills')), d)
check('Angemeldet: Suche nach vollem Nachnamen findet Anna', any(p['id'] == 2 for p in people(lena, '?q=beispiel')['items']))
check('Suche mit zwei Woertern (Vor- und Nachname, angemeldet)', any(p['id'] == 2 for p in people(lena, '?q=anna%20beispiel')['items']))
all_people = people(lena, '?per_page=60')
keys = [(p['_type'], p['id']) for p in all_people['items']]
check('Anbieter-Konto mit Nutzerkonto erscheint nicht doppelt (Anna nur als Nutzerin)', ('user', 2) in keys and ('owner', 4) not in keys, keys)
check('Keine System-Konten, keine Admins', not any(p.get('is_admin') for p in all_people['items'])
      and ('CrewKit', 'Community') not in {(p['firstName'], p['lastName']) for p in all_people['items']})

print('\n== Seiten ==')
total = all_people['total']
pages, seen = [], []
for page in range(1, total // 3 + 2):
    chunk = people(lena, f'?per_page=3&page={page}')
    pages.append(len(chunk['items']))
    seen += [(p['_type'], p['id']) for p in chunk['items']]
check(f'Alle {total} Personen ueber Seiten zu je 3, keine doppelt, keine fehlt', len(seen) == total == len(set(seen))
      and sorted(seen) == sorted(keys), (pages, len(seen), total))
check('Seite hinter dem Ende: leer, total stimmt', people(lena, '?per_page=3&page=999')['items'] == []
      and people(lena, '?per_page=3&page=999')['total'] == total)
check('per_page hoechstens 60, mindestens 1', people(lena, '?per_page=1000')['per_page'] == 60 and people(lena, '?per_page=0')['per_page'] == 1)
check('Ab 300 Personen fehlt niemand mehr (vorher Grenze 300 je Liste): Liste kennt alle aktiven Konten',
      total >= len([u for u in lena.get('/users?per_page=300').json or []]))

print('\n== Filter ==')
skills = people(lena)['skills']
if skills:
    s0 = skills[0]
    hit = people(lena, f'?skill={s0}')
    check(f'Skill-Filter „{s0}“: nur Personen mit diesem Skill', hit['total'] >= 1 and all(
        s0 in [((s.get('skill') or {}).get('name')) for s in (p.get('user_skills') or p.get('owner_skills') or [])] for p in hit['items']),
        hit['total'])
with app.app_context():
    Kira = User.query.get(7)
    old = (Kira.available_days, Kira.available_from, Kira.has_drivers_license, Kira.state)
    Kira.available_days, Kira.available_from, Kira.state = 'sa,so', None, 'Bayern'
    db.session.commit()
sat = date.today() + timedelta(days=(5 - date.today().weekday()) % 7)
mon = sat + timedelta(days=2)
check('Frei am Samstag: Kira dabei (angemeldet)', any(p['id'] == 7 for p in people(lena, f'?day={sat.isoformat()}')['items']))
check('Frei am Montag: Kira nicht dabei', not any(p['id'] == 7 and p['_type'] == 'user' for p in people(lena, f'?day={mon.isoformat()}')['items']))
check('Bundesland-Filter: Bayern = nur Kira', [p['id'] for p in people(lena, '?state=Bayern')['items']] == [7], people(lena, '?state=Bayern'))
with app.app_context():
    Kira = User.query.get(7)
    Kira.available_days, Kira.available_from, Kira.has_drivers_license, Kira.state = old
    db.session.commit()
lic = people(lena, '?has_drivers_license=true')
check('Fuehrerschein-Filter: nur Personen, die ihn zeigen', all(p.get('has_drivers_license') is True for p in lic['items']), lic['total'])

print('\n== Sperren sind keine oeffentlichen Daten (F131) ==')
with app.app_context():
    for uid in (5, 7):
        u = db.session.get(User, uid)
        u.is_account_locked, u.account_locked_until = True, datetime.utcnow() + timedelta(days=3)
        u.is_activity_restricted, u.activity_restricted_until = True, datetime.utcnow() + timedelta(days=3)
        u.account_locked_reason = u.activity_restricted_reason = 'GEHEIMER-SPERRGRUND'
    db.session.commit()
SPERR_KEYS = ('is_account_locked', 'account_locked_until', 'is_activity_restricted', 'activity_restricted_until')
for who, c in (('Gast', guest), ('Lena (andere Person)', lena)):
    for path in ('/users?per_page=300', '/people?per_page=60', '/user/5', '/user/7', '/projects'):
        body = c.get(path).get_data(as_text=True)
        found = [k for k in SPERR_KEYS if f'"{k}": true' in body or f'"{k}": "' in body] + (['Grund'] if 'GEHEIMER-SPERRGRUND' in body else [])
        check(f'{who} {path.split("?")[0]}: keine Sperr-Angaben anderer Personen', not found, found)
Kira = client('user', 7)
check('Kira sieht die eigene Sperre weiter (Banner ueber /check_session; sonst ist alles 403)',
      '"is_account_locked": true' in Kira.get('/check_session').get_data(as_text=True))

print(f"\n{sum(results)}/{len(results)} bestanden")
sys.exit(0 if all(results) else 1)
