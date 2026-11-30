#!/usr/bin/env python3
"""Ortssuche ueber den eigenen Server (core/geocode.py, routes/geo.py; Audit F148/F151, 2026-10-29). NUR LOKAL, OHNE NETZ:
Nominatim und OpenPLZ werden durch Testantworten ersetzt. Geprueft: nur Angemeldete bekommen Strassen-Vorschlaege, Treffer
bereinigt + ohne Doppelte, Zwischenspeicher (kein zweiter Abruf), 1-Abruf-je-Sekunde-Sperre -> 429, Dienst weg -> 502,
Karten-Punkt fuer Gaeste, PLZ -> Ort, Eingaben bereinigt (Steuerzeichen, Laenge).

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/geocode_check.py
"""
import atexit
import os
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

from app import app  # noqa: E402
from config import limiter  # noqa: E402
from flask_jwt_extended import create_access_token  # noqa: E402

import core.geocode as geo  # noqa: E402

limiter.enabled = False
results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def client(pid=None):
    c = app.test_client()
    if pid:
        with app.app_context():
            tok = create_access_token(identity={'id': pid, 'role': 'user', 'is_super_admin': False},
                                      additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        c.set_cookie('access_token_cookie', tok)
    return c


guest, anna = client(), client(2)

STREETS = [
    {'lat': '51.2', 'lon': '6.8', 'address': {'road': 'Musterstraße', 'postcode': '40213', 'city': 'Düsseldorf', 'state': 'Nordrhein-Westfalen'}},
    {'lat': '51.2', 'lon': '6.8', 'address': {'road': 'Musterstraße', 'postcode': '40213', 'city': 'Düsseldorf', 'state': 'Nordrhein-Westfalen'}},  # Doppelt
    {'lat': '51.0', 'lon': '6.0', 'address': {'suburb': 'Nur ein Stadtteil'}},                                                                    # ohne Strasse
    {'lat': '52.5', 'lon': '13.4', 'address': {'road': 'Musterweg', 'postcode': '10115', 'city': 'Berlin'}},                                       # Stadtstaat: kein state
]
calls = []
mode = {'fail': False, 'busy': False}


def fake_get(url, timeout=6):
    calls.append(url)
    if mode['fail']:
        raise geo.GeoUnavailable('Test')
    if 'openplzapi' in url:
        return [{'name': 'Lippstadt', 'federalState': {'name': 'Nordrhein-Westfalen'}}] if 'postalCode=59555' in url else []
    if 'limit=6' in url:
        return STREETS if 'Musterstra' in url else []
    return [{'lat': '51.2277', 'lon': '6.7735', 'address': {'road': 'Musterstraße'}}] if 'Musterstra' in url else []


geo._get_json = fake_get
geo._nominatim_allowed = lambda: not mode['busy']
geo._CACHE.clear()

print('\n== Strassen-Vorschlaege: nur Angemeldete, nur auf Abruf ==')
check('Gast: 401', guest.get('/geo/search?q=Musterstrasse').status_code == 401)
check('… und kein Abruf nach aussen', not calls, calls)
r = anna.get('/geo/search?q=Musterstraße 40213 Düsseldorf')
items = (r.json or {}).get('items', [])
check('Anna: 200 mit Vorschlaegen', r.status_code == 200 and items, (r.status_code, r.json))
check('… ohne Doppelte (gleiche Strasse + PLZ) und ohne Treffer ohne Strasse', [i['street'] for i in items] == ['Musterstraße', 'Musterweg'], items)
check('… Stadtstaat Berlin: Bundesland = Berlin', items and items[-1]['state'] == 'Berlin', items)
check('… Form {street, postal_code, city, state}', items and set(items[0]) == {'street', 'postal_code', 'city', 'state'}, items[:1])
url = calls[0] if calls else ''
check('Abruf nach aussen: nur Deutschland, hoechstens 6 Treffer, Suchtext dabei', 'countrycodes=de' in url and 'limit=6' in url and 'Musterstra' in url, url)
check('… User-Agent nennt CrewKit + Kontakt', 'CrewKit' in geo.USER_AGENT and 'support@example.org' in geo.USER_AGENT)
n = len(calls)
r = anna.get('/geo/search?q=MUSTERSTRASSE 40213 DÜSSELDORF'.replace('STRASSE', 'STRAßE').lower().replace('straße', 'straße'))
check('Zweite gleiche Suche (andere Gross-/Kleinschreibung): aus dem Speicher, kein Abruf', len(calls) == n and r.status_code == 200, (len(calls), n))
r = anna.get('/geo/search?q=abc')
check('Unter 4 Zeichen: leere Liste, kein Abruf', r.status_code == 200 and r.json == {'items': []} and len(calls) == n, (r.json, len(calls), n))
check('Steuerzeichen und Zeilenumbrueche werden entfernt', geo.clean_query('Muster\x00stra\nße\t 12') == 'Muster stra ße 12', geo.clean_query('Muster\x00stra\nße\t 12'))
check('Suchtext hoechstens 200 Zeichen', len(geo.clean_query('x' * 900)) == 200)
n = len(calls)
r = anna.get('/geo/search?q=Nirgendwostrasse 99')
check('Nichts gefunden: 200 mit leerer Liste', r.status_code == 200 and r.json == {'items': []}, r.json)
anna.get('/geo/search?q=Nirgendwostrasse 99')
check('… auch "nichts gefunden" wird gemerkt (ein Abruf)', len(calls) == n + 1, (len(calls), n))

print('\n== Sperre: hoechstens 1 Abruf je Sekunde, Dienst weg ==')
mode['busy'] = True
n = len(calls)
r = anna.get('/geo/search?q=Musterstraße Neuhausen')
check('Zu viele Abrufe: 429 mit verstaendlicher Meldung', r.status_code == 429 and 'ausgelastet' in ((r.json or {}).get('error') or ''), (r.status_code, r.json))
check('… und nichts geht nach aussen', len(calls) == n, (len(calls), n))
check('… aber Treffer aus dem Speicher gehen trotzdem', anna.get('/geo/search?q=Musterstraße 40213 Düsseldorf').status_code == 200)
mode['busy'] = False
mode['fail'] = True
r = anna.get('/geo/search?q=Musterstraße Altstadt')
check('Dienst nicht erreichbar: 502 mit Hinweis "von Hand eintragen"', r.status_code == 502 and 'von Hand' in ((r.json or {}).get('error') or ''), (r.status_code, r.json))
check('… keine Fehlertexte des Dienstes in der Antwort', 'Test' not in (r.get_data(as_text=True)))
mode['fail'] = False

print('\n== Adresse -> Punkt (Karte auf Detailseiten, auch fuer Gaeste) ==')
r = guest.get('/geo/place?q=Musterstraße 1, 40213 Düsseldorf')
check('Gast: Punkt mit Strassen-Ebene', r.status_code == 200 and r.json.get('street_level') is True and abs(r.json.get('lat') - 51.2277) < 1e-6, r.json)
n = len(calls)
guest.get('/geo/place?q=Musterstraße 1, 40213 Düsseldorf')
check('… gemerkt: zweiter Besuch ohne Abruf', len(calls) == n, (len(calls), n))
r = guest.get('/geo/place?q=Irgendwo im Nichts')
check('Unbekannte Adresse: leere Antwort {}', r.status_code == 200 and r.json == {}, r.json)
n = len(calls)
r = guest.get('/geo/place?q=ab')
check('Unter 3 Zeichen: {} ohne Abruf', r.json == {} and len(calls) == n, (r.json, len(calls), n))

print('\n== PLZ -> Ort (nur fuer PLZ, die die Browser-Daten nicht kennen) ==')
r = guest.get('/geo/ort?plz=59555')
check('59555 -> Lippstadt, Nordrhein-Westfalen', r.status_code == 200 and r.json == {'city': 'Lippstadt', 'state': 'Nordrhein-Westfalen'}, r.json)
n = len(calls)
guest.get('/geo/ort?plz=59555')
check('… gemerkt', len(calls) == n)
n = len(calls)
check('Keine gueltige PLZ (abc, 4 Stellen, 6 Stellen): {} ohne Abruf', all(guest.get(f'/geo/ort?plz={p}').json == {} for p in ('abc', '5955', '595551', '')) and len(calls) == n, len(calls) - n)
check('Unbekannte PLZ: {}', guest.get('/geo/ort?plz=99999').json == {})

print('\n== Datenschutz: nichts Persoenliches wandert nach aussen ==')
check('Nur Suchtext in der Adresse nach aussen: keine Cookie-/Konto-Angaben', all('anna' not in u.lower() and 'token' not in u.lower() for u in calls), calls[:2])

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
