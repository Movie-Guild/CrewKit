"""PLZ -> Kartenbereich fuer die Kartenansicht in Entdecken (2026-10-20, Vorbild Airbnb/Kleinanzeigen). Je PLZ EIN Aufruf bei
OpenStreetMap-Nominatim (Nutzungsregeln: hoechstens 1 Anfrage/Sekunde, eigener User-Agent, Ergebnisse speichern), danach
nur noch aus der Datenbank. Uebertragen wird nur die PLZ -- keine Adresse, keine Person."""
import json
import re
import time
from datetime import datetime
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from config import db
from models import Equipment, PostalGeo

USER_AGENT = 'CrewKit/1.0 (+https://example.org; Kartenansicht, PLZ-Mittelpunkte)'
PLZ_RE = re.compile(r'^\d{5}$', re.ASCII)   # nur 0-9 (\d allein nimmt auch arabische Ziffern)


def centroids(postal_codes):
    """{plz: (lat, lon)} fuer bekannte PLZ."""
    codes = {p for p in postal_codes if p and PLZ_RE.match(p)}
    if not codes:
        return {}
    rows = PostalGeo.query.filter(PostalGeo.postal_code.in_(codes), PostalGeo.failed.is_(False)).all()
    return {r.postal_code: (r.latitude, r.longitude) for r in rows if r.latitude is not None}


_LAST_LOOKUP = [0.0]


def centroid_for(plz, lookup=None):
    """(lat, lon) einer PLZ fuer die Umkreis-Suche (2026-10-21, B6) oder None. Erst aus der Datenbank; sonst EIN Aufruf bei
    Nominatim (hoechstens 1/Sekunde, Ergebnis -- auch "unbekannt" -- wird gespeichert). Uebertragen wird nur die PLZ."""
    if not plz or not PLZ_RE.match(plz):
        return None
    row = PostalGeo.query.filter_by(postal_code=plz).first()
    if row is not None:
        return (row.latitude, row.longitude) if not row.failed and row.latitude is not None else None
    # Nie warten (live nur 2 Server-Prozesse): kam gerade ein Aufruf, lieber "unbekannt" -- die Oberflaeche filtert dann
    # nach Bundesland. Unbekannte PLZ werden gespeichert, also hoechstens ein Aufruf je PLZ.
    if time.time() - _LAST_LOOKUP[0] < 1.1:
        return None
    _LAST_LOOKUP[0] = time.time()
    try:
        hit = (lookup or (lambda p: _nominatim(p, timeout=4)))(plz)
    except Exception:  # noqa: BLE001 -- Netz weg: nichts speichern, spaeter erneut
        return None
    db.session.add(PostalGeo(postal_code=plz, latitude=hit[0] if hit else None, longitude=hit[1] if hit else None,
                             failed=hit is None, looked_up_at=datetime.utcnow()))
    db.session.commit()
    return hit


def _nominatim(plz, timeout=10):
    url = 'https://nominatim.openstreetmap.org/search?' + urlencode(
        {'postalcode': plz, 'country': 'de', 'format': 'json', 'limit': 1})
    with urlopen(Request(url, headers={'User-Agent': USER_AGENT}), timeout=timeout) as res:
        data = json.loads(res.read().decode('utf-8'))
    if data:
        return round(float(data[0]['lat']), 3), round(float(data[0]['lon']), 3)
    return None


def fill_missing(limit=30, log=print, lookup=_nominatim, pause=1.1):
    """PLZ aktiver Anzeigen ohne gespeicherten Mittelpunkt nachschlagen (Zeitplaner, alle 20 Minuten)."""
    known = {r.postal_code for r in PostalGeo.query.with_entities(PostalGeo.postal_code).all()}
    wanted = [p for (p,) in db.session.query(Equipment.postal_code).filter(Equipment.is_active.is_(True)).distinct()
              if p and PLZ_RE.match(p) and p not in known][:limit]
    done = 0
    for i, plz in enumerate(wanted):
        if i:
            time.sleep(pause)
        try:
            hit = lookup(plz)
        except Exception as exc:  # noqa: BLE001 -- Netz weg: beim naechsten Lauf erneut
            log(f'PLZ {plz}: {exc}')
            break
        db.session.add(PostalGeo(postal_code=plz, latitude=hit[0] if hit else None, longitude=hit[1] if hit else None,
                                 failed=hit is None, looked_up_at=datetime.utcnow()))
        db.session.commit()
        done += 1
    if done:
        log(f'{done} PLZ-Mittelpunkte gespeichert')
    return done
