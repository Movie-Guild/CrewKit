"""Kalender-Abgleich per iCal (2026-10-06, offener Standard RFC 5545, keine Fremd-Bibliothek).

Export: geheimer Link /equipment/<id>/calendar.ics?token=... mit gebuchten und gesperrten Tagen
        (ohne Namen -- nur "Gebucht"/"Gesperrt"), z. B. fuer Google/Apple-Kalender.
Import: https-Link eines anderen Kalenders (z. B. eigener Verleih-Kalender) -> diese Tage werden
        als gesperrt eingetragen (Grund IMPORT_REASON) und bei jedem Abgleich ersetzt.
Sicherheit beim Import (F124, 2026-10-30): nur https auf Port 443, ohne Benutzername im Link, keine Weiterleitungen. Der Name wird
EINMAL aufgeloest; jede Antwort-Adresse muss weltweit erreichbar sein (kein internes Netz, kein Docker-Netz, kein 100.64.0.0/10,
kein Link-Local/Cloud-Metadaten). Die Verbindung geht dann an genau diese geprueften Adressen (TLS-Name und Host-Kopfzeile bleiben der
Anzeigename) -- eine zweite Aufloesung gibt es nicht, DNS-Rebinding laeuft ins Leere. Harte Gesamt-Zeitgrenze, Groessenlimit.
"""
import http.client
import ipaddress
import re
import secrets
import socket
import ssl
import threading
import time
from datetime import date, datetime, timedelta
from urllib.parse import quote, urlparse

IMPORT_REASON = 'Kalender-Import'
MAX_BYTES = 1_000_000
HORIZON_DAYS = 365
CONNECT_TIMEOUT = 10      # Sekunden je Verbindungsversuch
FETCH_DEADLINE = 15       # Sekunden insgesamt (Verbindung + Antwort); danach wird die Verbindung hart getrennt


def new_token():
    return secrets.token_urlsafe(24)


_CONTROL = re.compile(r'[\x00-\x08\x0b-\x1f\x7f]')


def escape_text(text):
    """TEXT-Wert nach RFC 5545: Steuerzeichen weg, \\ ; , und Zeilenumbruch maskiert -- ein Umbruch im Namen koennte sonst eigene Zeilen/Termine einschleusen."""
    text = _CONTROL.sub('', str(text or '')).replace('\r\n', '\n').replace('\r', '\n')
    return text.replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,').replace('\n', '\\n')


def _fold(line):
    """RFC 5545: hoechstens 75 Oktette je Zeile, Fortsetzung beginnt mit einem Leerzeichen. Nie mitten in einem Zeichen trennen
    (Umlaute und "–" brauchen 2-3 Byte; bis 2026-11-04 wurde nach 70 ZEICHEN getrennt -- bei Umlaut-Namen zu lang fuer strenge Kalender)."""
    out, current, size = [], '', 0
    for char in line:
        width = len(char.encode())
        if size + width > 75:
            out.append(current)
            current, size = ' ', 1
        current += char
        size += width
    out.append(current)
    return '\r\n'.join(out)


def export(equipment):
    from core.rental_flow import local_day
    from models import CartItem, EquipmentBlockedDate, RentalAgreement
    stamp = datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')
    lines = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//CrewKit//Kalender//DE', 'CALSCALE:GREGORIAN',
             _fold('X-WR-CALNAME:' + escape_text(f'CrewKit – {equipment.name}'))]
    rows = (RentalAgreement.query.join(CartItem, RentalAgreement.cart_item_id == CartItem.id)
            .filter(CartItem.equipment_id == equipment.id,
                    RentalAgreement.agreement_status.in_(('both-accepted', 'active'))).all())
    for a in rows:
        start, end = local_day(a.rental_start_date), local_day(a.rental_end_date)
        if not start or not end:
            continue
        lines += ['BEGIN:VEVENT', f'UID:crewkit-agreement-{a.id}@crewkit', f'DTSTAMP:{stamp}',
                  f'DTSTART;VALUE=DATE:{start.strftime("%Y%m%d")}',
                  f'DTEND;VALUE=DATE:{(end + timedelta(days=1)).strftime("%Y%m%d")}',
                  'SUMMARY:Gebucht (CrewKit)', 'END:VEVENT']
    for b in EquipmentBlockedDate.query.filter_by(equipment_id=equipment.id).all():
        if b.reason == IMPORT_REASON:
            continue   # nicht zurueckspiegeln, was aus dem anderen Kalender kam
        lines += ['BEGIN:VEVENT', f'UID:crewkit-block-{b.id}@crewkit', f'DTSTAMP:{stamp}',
                  f'DTSTART;VALUE=DATE:{b.date.strftime("%Y%m%d")}',
                  f'DTEND;VALUE=DATE:{(b.date + timedelta(days=1)).strftime("%Y%m%d")}',
                  'SUMMARY:Gesperrt (CrewKit)', 'END:VEVENT']
    lines.append('END:VCALENDAR')
    return '\r\n'.join(lines) + '\r\n'


def _resolve(host, port):
    """Alle Adressen zu einem Namen (eigene Funktion, damit der Test die Aufloesung ersetzen kann)."""
    return [info[4][0] for info in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]


def _public(address):
    """Nur Adressen aus dem oeffentlichen Internet: nicht privat/intern/Loopback/Link-Local/reserviert/Multicast, nicht 100.64.0.0/10."""
    try:
        ip = ipaddress.ip_address(address.split('%')[0])
    except ValueError:
        return False
    return ip.is_global and not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast
                                 or ip.is_unspecified)


def public_target(url):
    """(Name, [Adressen], Pfad, Fehlertext). Fehlertext None = in Ordnung. Loest den Namen EINMAL auf und prueft jede Adresse."""
    parsed = urlparse(url or '')
    if parsed.scheme != 'https' or not parsed.hostname:
        return None, [], '', 'Bitte einen https-Link angeben'
    if parsed.username or parsed.password:
        return None, [], '', 'Bitte den Link ohne Benutzername und Passwort angeben'
    try:
        port = parsed.port
    except ValueError:
        port = -1
    if port not in (None, 443):
        return None, [], '', 'Bitte einen Link ohne eigenen Port angeben (nur Standard-https)'
    try:
        addresses = _resolve(parsed.hostname, 443)
    except (OSError, UnicodeError):
        return None, [], '', 'Adresse nicht erreichbar'
    if not addresses or not all(_public(a) for a in addresses):
        return None, [], '', 'Diese Adresse ist nicht erlaubt'
    path = quote(parsed.path or '/', safe="/%:@!$&'()*+,;=-._~")
    if parsed.query:
        path += '?' + quote(parsed.query, safe="=&%+:/?,;@!$'()*-._~")
    return parsed.hostname, addresses, path, None


def check_url(url):
    """Fehlertext oder None (Pruefung beim Speichern des Links)."""
    return public_target(url)[3]


class _PinnedHTTPS(http.client.HTTPSConnection):
    """HTTPS-Verbindung zu schon geprueften Adressen. TLS-Name (SNI), Zertifikatspruefung und Host-Kopfzeile bleiben der Anzeigename."""

    def __init__(self, host, addresses, port=443, timeout=CONNECT_TIMEOUT, context=None):
        super().__init__(host, port, timeout=timeout, context=context or ssl.create_default_context())
        self._addresses = list(addresses)

    def connect(self):
        error = OSError('keine Adresse')
        for address in self._addresses:    # wie urllib: die naechste probieren, wenn z. B. IPv6 nicht erreichbar ist
            try:
                sock = socket.create_connection((address, self.port), self.timeout)
                break
            except OSError as exc:
                error = exc
        else:
            raise error
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def _fetch_pinned(host, addresses, port, path, deadline=FETCH_DEADLINE, context=None):
    """(Text, Fehlertext). Eine Verbindung, keine Weiterleitung, hartes Zeitlimit und Groessenlimit."""
    conn = _PinnedHTTPS(host, addresses, port, context=context)

    expired = []

    def abort():    # trennt auch eine Gegenstelle, die Kopfzeilen oder Daten tropfenweise schickt
        expired.append(True)
        try:
            conn.sock.shutdown(socket.SHUT_RDWR)
        except (AttributeError, OSError):
            pass

    timer = threading.Timer(deadline, abort)
    timer.daemon = True
    timer.start()
    started = time.monotonic()
    try:
        conn.request('GET', path, headers={'User-Agent': 'CrewKit-Kalender/1.0', 'Accept': 'text/calendar, text/plain;q=0.9, */*;q=0.1',
                                           'Accept-Encoding': 'identity'})
        response = conn.getresponse()
        if 300 <= response.status < 400:
            return None, 'Der Link leitet weiter. Bitte den direkten Link des Kalenders verwenden'
        if response.status != 200:
            return None, f'Kalender nicht abrufbar (HTTP {response.status})'
        chunks, size = [], 0
        while True:
            chunk = response.read(16384)
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
            if size > MAX_BYTES:
                return None, 'Kalender ist zu groß'
        # Ein getrennter Socket meldet unter Linux einfach "Ende" (macOS: Fehler) -- abgeschnittene Antworten NIE als vollstaendig annehmen
        if expired:
            return None, 'Kalender antwortet zu langsam'
        if response.length:    # laut Content-Length fehlen noch Bytes
            return None, 'Die Antwort des Kalenders ist unvollständig'
        return b''.join(chunks).decode('utf-8', 'replace'), None
    except Exception as exc:  # noqa: BLE001
        if expired or time.monotonic() - started >= deadline - 0.5:
            return None, 'Kalender antwortet zu langsam'
        return None, f'Kalender nicht abrufbar ({type(exc).__name__})'
    finally:
        timer.cancel()
        conn.close()


def fetch(url):
    """(Text, Fehlertext) fuer einen Import-Link. Der Name wird hier genau einmal aufgeloest und die Verbindung an diese Adressen gebunden."""
    host, addresses, path, error = public_target(url)
    if error:
        return None, error
    return _fetch_pinned(host, addresses, 443, path)


def _parse_date(value):
    value = value.strip()
    try:
        return datetime.strptime(value[:8], '%Y%m%d').date()
    except ValueError:
        return None


def parse_busy_days(text):
    """Alle belegten Tage aus einem iCal-Text (ganztaegig oder mit Uhrzeit, DTEND exklusiv)."""
    days, start, end = set(), None, None
    unfolded = text.replace('\r\n ', '').replace('\n ', '')
    for raw in unfolded.splitlines():
        line = raw.strip()
        if line == 'BEGIN:VEVENT':
            start = end = None
        elif line.startswith('DTSTART'):
            start = _parse_date(line.split(':', 1)[-1])
        elif line.startswith('DTEND'):
            end = _parse_date(line.split(':', 1)[-1])
        elif line == 'END:VEVENT' and start:
            last = (end - timedelta(days=1)) if end and end > start else start
            if (last - start).days > HORIZON_DAYS:
                last = start + timedelta(days=HORIZON_DAYS)
            d = start
            while d <= last:
                days.add(d)
                d += timedelta(days=1)
    return days


def sync(equipment):
    """Import-Link abrufen und gesperrte Tage ersetzen. (anzahl, fehler)"""
    from config import db
    from models import EquipmentBlockedDate
    url = equipment.ical_import_url
    if not url:
        return 0, None
    text, error = fetch(url)
    if error:
        return 0, error
    today, horizon = date.today(), date.today() + timedelta(days=HORIZON_DAYS)
    days = {d for d in parse_busy_days(text) if today <= d <= horizon}
    EquipmentBlockedDate.query.filter_by(equipment_id=equipment.id, reason=IMPORT_REASON).delete()
    own = {b.date for b in EquipmentBlockedDate.query.filter_by(equipment_id=equipment.id).all()}
    for d in sorted(days - own):
        db.session.add(EquipmentBlockedDate(equipment_id=equipment.id, date=d, reason=IMPORT_REASON))
    equipment.ical_synced_at = datetime.utcnow()
    db.session.commit()
    return len(days), None
