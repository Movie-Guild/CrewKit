"""Ortssuche ueber den eigenen Server: Strassen-Vorschlaege, Adresse -> Punkt, PLZ -> Ort (Audit F148/F151, 29.10.2026).

Bis dahin fragte der Browser jeder Person selbst bei Nominatim (OpenStreetMap Foundation) und OpenPLZ nach: beim Tippen
(Nominatim verbietet Autocomplete), mit der IP-Adresse der Person und jeder halb getippten Adresse. Jetzt fragt nur der Server:
- Nominatim hoechstens 1x je Sekunde fuer ALLE Prozesse zusammen (Zaehler im Valkey, wie die anderen Grenzen; ohne Valkey je Prozess),
  erkennbarer User-Agent mit Kontakt, Treffer 30 Tage im Speicher dieses Prozesses (nicht in der Datenbank: Suchtexte bleiben ohne
  Personenbezug und ueberleben keinen Neustart).
- Strassen-Vorschlaege nur auf Knopfdruck (nicht beim Tippen) und nur fuer Angemeldete (routes/geo.py).
Nach aussen geht nur der Suchtext -- keine IP, kein Konto, kein Cookie.
"""
import json
import os
import re
import threading
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from limits import RateLimitItemPerSecond
from limits.storage import storage_from_string
from limits.strategies import FixedWindowRateLimiter

USER_AGENT = 'CrewKit/1.0 (+https://example.org; Ortssuche; support@example.org)'
NOMINATIM_URL = 'https://nominatim.openstreetmap.org/search'
OPENPLZ_URL = 'https://openplzapi.org/de/Localities'
CITY_STATES = ('Berlin', 'Hamburg', 'Bremen')   # Stadtstaaten: Nominatim liefert dort kein eigenes "state"
PLZ_RE = re.compile(r'^\d{5}$', re.ASCII)   # nur 0-9 (\d allein nimmt auch arabische Ziffern)
CACHE_SECONDS = 30 * 24 * 3600          # Treffer
CACHE_SECONDS_EMPTY = 24 * 3600         # "nichts gefunden" kuerzer, damit neue Orte bald auftauchen
CACHE_MAX = 2000
MAX_QUERY = 200


class GeoBusy(Exception):
    """Gerade zu viele Abfragen (Nominatim: 1 je Sekunde) -- bitte gleich noch einmal."""


class GeoUnavailable(Exception):
    """Der Dienst ist nicht erreichbar oder antwortet nicht verwertbar."""


_MISS = object()
_CACHE = {}
_LOCK = threading.Lock()


def _cache_get(key):
    with _LOCK:
        hit = _CACHE.get(key)
        if hit and hit[0] > time.time():
            return hit[1]
        _CACHE.pop(key, None)
    return _MISS


def _cache_put(key, value, seconds):
    with _LOCK:
        if len(_CACHE) >= CACHE_MAX:   # die aeltesten 10 % raus
            for old in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:CACHE_MAX // 10]:
                del _CACHE[old]
        _CACHE[key] = (time.time() + seconds, value)


def _make_strategy():
    uri = os.getenv('RATELIMIT_STORAGE_URI', 'memory://')
    options = {'socket_connect_timeout': 1, 'socket_timeout': 1} if uri.startswith('redis') else {}
    return FixedWindowRateLimiter(storage_from_string(uri, **options))


_STRATEGY = _make_strategy()
_ONE_PER_SECOND = RateLimitItemPerSecond(1)
_LAST_LOCAL = [0.0]


def _nominatim_allowed():
    """True, wenn jetzt (ueber alle Prozesse) ein Nominatim-Abruf erlaubt ist -- zaehlt den Abruf mit."""
    try:
        return _STRATEGY.hit(_ONE_PER_SECOND, 'geocode', 'nominatim')
    except Exception:  # noqa: BLE001 -- Valkey nicht erreichbar: wenigstens je Prozess 1 je Sekunde
        now = time.time()
        if now - _LAST_LOCAL[0] < 1.1:
            return False
        _LAST_LOCAL[0] = now
        return True


def _get_json(url, timeout=6):
    try:
        with urlopen(Request(url, headers={'User-Agent': USER_AGENT, 'Accept-Language': 'de', 'Accept': 'application/json'}),
                     timeout=timeout) as res:
            return json.loads(res.read(500_000).decode('utf-8'))
    except Exception as exc:  # noqa: BLE001 -- Netz weg, Zeitlimit, kaputte Antwort: alles "nicht erreichbar"
        raise GeoUnavailable(type(exc).__name__) from exc


def clean_query(text):
    """Suchtext: Leerraum zusammenfassen, Steuerzeichen raus, hoechstens MAX_QUERY Zeichen."""
    text = re.sub(r'[\x00-\x1f\x7f]', ' ', str(text or ''))
    return ' '.join(text.split())[:MAX_QUERY]


def _nominatim(params):
    if not _nominatim_allowed():
        raise GeoBusy()
    data = _get_json(NOMINATIM_URL + '?' + urlencode(params))
    if not isinstance(data, list):
        raise GeoUnavailable('Antwort')
    return data


def search_streets(query):
    """Strassen-Vorschlaege [{street, postal_code, city, state}] (bis 6, ohne Doppelte). Leer unter 4 Zeichen."""
    query = clean_query(query)
    if len(query) < 4:
        return []
    key = ('street', query.lower())
    hit = _cache_get(key)
    if hit is not _MISS:
        return hit
    data = _nominatim({'q': query + ', Deutschland', 'format': 'json', 'addressdetails': 1, 'countrycodes': 'de', 'limit': 6})
    items, seen = [], set()
    for row in data:
        address = row.get('address') or {}
        road = address.get('road')
        if not road:
            continue
        city = address.get('city') or address.get('town') or address.get('village') or address.get('municipality') or ''
        item = {'street': road, 'postal_code': address.get('postcode') or '', 'city': city,
                'state': address.get('state') or (city if city in CITY_STATES else '')}
        if (item['street'], item['postal_code']) not in seen:   # derselbe Strassenzug taucht mit mehreren OSM-Abschnitten auf
            seen.add((item['street'], item['postal_code']))
            items.append(item)
    _cache_put(key, items, CACHE_SECONDS if items else CACHE_SECONDS_EMPTY)
    return items


def place(query):
    """Adresse -> Punkt fuer die Karte: {lat, lon, street_level} oder {} (nichts gefunden). street_level = Treffer auf Strassen-Ebene."""
    query = clean_query(query)
    if len(query) < 3:
        return {}
    key = ('place', query.lower())
    hit = _cache_get(key)
    if hit is not _MISS:
        return hit
    data = _nominatim({'format': 'json', 'addressdetails': 1, 'q': query, 'limit': 1})
    result = {}
    if data:
        try:
            result = {'lat': float(data[0]['lat']), 'lon': float(data[0]['lon']),
                      'street_level': bool((data[0].get('address') or {}).get('road'))}
        except (KeyError, TypeError, ValueError):
            result = {}
    _cache_put(key, result, CACHE_SECONDS if result else CACHE_SECONDS_EMPTY)
    return result


def locality(plz):
    """PLZ -> {city, state} (OpenPLZ, nur fuer PLZ, die die eingebauten Daten im Browser nicht kennen) oder {}."""
    plz = str(plz or '').strip()
    if not PLZ_RE.match(plz):
        return {}
    key = ('plz', plz)
    hit = _cache_get(key)
    if hit is not _MISS:
        return hit
    data = _get_json(OPENPLZ_URL + '?' + urlencode({'postalCode': plz}))
    result = {}
    if isinstance(data, list) and data and isinstance(data[0], dict):
        name = str(data[0].get('name') or '')[:80]
        if name:
            result = {'city': name, 'state': str((data[0].get('federalState') or {}).get('name') or '')[:80]}
    _cache_put(key, result, CACHE_SECONDS if result else CACHE_SECONDS_EMPTY)
    return result
