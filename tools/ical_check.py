#!/usr/bin/env python3
"""Kalender-Import (core/ical.py) gegen Missbrauch, OHNE Netz (Audit F124, 30.10.2026). NUR LOKAL.

Geprueft:
  1. Link-Regeln: nur https auf Port 443, ohne Benutzername, nur weltweit erreichbare Adressen (kein 10.x/127.x/192.168.x, kein
     100.64.0.0/10, keine Cloud-Metadaten 169.254.169.254, kein IPv6-Loopback/ULA/Link-Local, kein IPv4-in-IPv6), eine einzige
     private Adresse in der Antwort reicht zur Ablehnung.
  2. DNS-Rebinding: der Name wird genau EINMAL aufgeloest; die Verbindung geht an die geprueften Adressen, eine zweite (interne)
     Antwort des Namensdienstes wird nie gefragt.
  3. Echte Verbindung zu einem lokalen TLS-Server (selbst erzeugtes Zertifikat nur fuer "kalender.test"): Name/SNI/Host kommen
     vom Link, nicht von der IP; falscher Zertifikatsname -> Fehler; Weiterleitung, 404, zu grosse Antwort, tropfenweise Antwort
     (harte Zeitgrenze) -> klare Fehler; naechste Adresse wird probiert, wenn die erste nicht geht.
  4. sync(): Tage werden eingetragen, bei einem Fehler bleiben die alten Tage stehen.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/ical_check.py
"""
import atexit
import datetime
import http.server
import os
import socket
import sqlite3
import ssl
import sys
import tempfile
import threading
import time
from datetime import date, timedelta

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
from config import db  # noqa: E402
from cryptography import x509  # noqa: E402
from cryptography.hazmat.primitives import hashes, serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID  # noqa: E402
from models import Equipment, EquipmentBlockedDate  # noqa: E402

import core.ical as ical  # noqa: E402

results = []


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


# ---------- 1. Link-Regeln ----------
print('\n== Link-Regeln (nur https, Port 443, nur oeffentliche Adressen) ==')
names = {}


def fake_resolve(host, port):
    if host not in names:
        raise socket.gaierror('Name or service not known')
    return list(names[host])


real_resolve = ical._resolve
ical._resolve = fake_resolve
names.update({
    'ok.example': ['93.184.216.34'], 'ok6.example': ['2606:4700:4700::1111'], 'dual.example': ['93.184.216.34', '2606:4700:4700::1111'],
    'privat.example': ['10.0.0.5'], 'heim.example': ['192.168.1.20'], 'docker.example': ['172.17.0.2'], 'loop.example': ['127.0.0.1'],
    'cgnat.example': ['100.64.0.7'], 'meta.example': ['169.254.169.254'], 'v6loop.example': ['::1'], 'ula.example': ['fc00::5'],
    'v6ll.example': ['fe80::1'], 'mapped.example': ['::ffff:10.0.0.1'], 'null.example': ['0.0.0.0'], 'multi.example': ['224.0.0.1'],
    'testnet.example': ['192.0.2.1'], 'mixed.example': ['93.184.216.34', '10.0.0.5'], 'leer.example': [],
})
check('Gueltiger Link (Name -> oeffentliche Adresse): kein Fehler', ical.check_url('https://ok.example/kalender.ics') is None)
check('… auch IPv6 und IPv4+IPv6 gemischt', ical.check_url('https://ok6.example/a.ics') is None and ical.check_url('https://dual.example/a.ics') is None)
check('… ausdruecklich Port 443 ist erlaubt', ical.check_url('https://ok.example:443/a.ics') is None)
for label, url in [('http statt https', 'http://ok.example/a.ics'), ('ftp', 'ftp://ok.example/a.ics'), ('leer', ''), ('kein Name', 'https:///a.ics'),
                   ('nur Wort', 'kalender'), ('file', 'file:///etc/passwd')]:
    check(f'Abgelehnt: {label}', ical.check_url(url) == 'Bitte einen https-Link angeben', ical.check_url(url))
check('Abgelehnt: Benutzername/Passwort im Link', 'ohne Benutzername' in (ical.check_url('https://nutzer:geheim@ok.example/a.ics') or ''))
check('Abgelehnt: eigener Port (8443, 22, 6379, 80)', all('ohne eigenen Port' in (ical.check_url(f'https://ok.example:{p}/a.ics') or '')
                                                           for p in (8443, 22, 6379, 80)))
check('Abgelehnt: ungueltiger Port (99999)', 'ohne eigenen Port' in (ical.check_url('https://ok.example:99999/a.ics') or ''))
check('Abgelehnt: Name nicht aufloesbar', ical.check_url('https://gibtsnicht.example/a.ics') == 'Adresse nicht erreichbar')
check('Abgelehnt: Name ohne Adresse', ical.check_url('https://leer.example/a.ics') == 'Diese Adresse ist nicht erlaubt')
for host in ('privat', 'heim', 'docker', 'loop', 'cgnat', 'meta', 'v6loop', 'ula', 'v6ll', 'mapped', 'null', 'multi', 'testnet'):
    check(f'Abgelehnt: {host}.example -> {names[host + ".example"][0]} (nicht oeffentlich)',
          ical.check_url(f'https://{host}.example/a.ics') == 'Diese Adresse ist nicht erlaubt', ical.check_url(f'https://{host}.example/a.ics'))
check('Abgelehnt: eine einzige interne Adresse in der Antwort genuegt (public + 10.0.0.5)',
      ical.check_url('https://mixed.example/a.ics') == 'Diese Adresse ist nicht erlaubt')
ical._resolve = real_resolve   # ab hier wieder die echte Aufloesung: Adress-Schreibweisen brauchen kein Netz
plain = ('https://127.0.0.1/a.ics', 'https://localhost/a.ics', 'https://10.1.2.3/a.ics', 'https://169.254.169.254/latest/meta-data/',
         'https://[::1]/a.ics', 'https://100.64.0.1/a.ics', 'https://192.168.0.1/a.ics', 'https://0.0.0.0/a.ics', 'https://[::ffff:127.0.0.1]/a.ics')
odd = ('https://2130706433/a.ics', 'https://0x7f000001/a.ics')   # je nach Betriebssystem: erkannt (-> "nicht erlaubt") oder nicht aufloesbar
check('Echte Aufloesung: Adress-Schreibweisen (127.0.0.1, localhost, [::1], 10.x, Cloud-Metadaten, 100.64.x, [::ffff:127.0.0.1] ...) -> "nicht erlaubt"',
      all(ical.check_url(u) == 'Diese Adresse ist nicht erlaubt' for u in plain), [(u, ical.check_url(u)) for u in plain if ical.check_url(u) != 'Diese Adresse ist nicht erlaubt'])
check('… auch krumme Schreibweisen (2130706433, 0x7f000001) werden abgelehnt (egal ob als intern erkannt oder nicht aufloesbar)',
      all(ical.check_url(u) in ('Diese Adresse ist nicht erlaubt', 'Adresse nicht erreichbar') for u in odd), [(u, ical.check_url(u)) for u in odd])
ical._resolve = fake_resolve
host, addrs, path, err = ical.public_target('https://ok.example/Küche/Plan%20A.ics?x=ä&b=1')
check('Pfad: Umlaute werden kodiert, vorhandene %-Zeichen bleiben', path == '/K%C3%BCche/Plan%20A.ics?x=%C3%A4&b=1', path)
check('Rueckgabe: Name, Adressen, kein Fehler', (host, addrs, err) == ('ok.example', ['93.184.216.34'], None), (host, addrs, err))

# ---------- 2. DNS-Rebinding ----------
print('\n== DNS-Rebinding: Name wird genau einmal aufgeloest, Verbindung an die geprueften Adressen ==')
calls = []


def rebinding_resolve(host, port):
    calls.append(host)
    return ['93.184.216.34'] if len(calls) == 1 else ['127.0.0.1']    # erst oeffentlich, danach intern


recorded = {}


def fake_fetch(host, addresses, port, path, deadline=ical.FETCH_DEADLINE, context=None):
    recorded.update(host=host, addresses=addresses, port=port, path=path)
    return 'BEGIN:VCALENDAR\r\nEND:VCALENDAR\r\n', None


ical._resolve, real_fetch = rebinding_resolve, ical._fetch_pinned
ical._fetch_pinned = fake_fetch
text, error = ical.fetch('https://rebind.example/a.ics')
check('fetch(): genau EINE Aufloesung (die zweite, interne Antwort wird nie gefragt)', len(calls) == 1, calls)
check('… Verbindung an die geprueften Adressen, Port 443, Name bleibt der Link-Name',
      recorded == {'host': 'rebind.example', 'addresses': ['93.184.216.34'], 'port': 443, 'path': '/a.ics'}, recorded)
check('… Ergebnis: Text, kein Fehler', text and error is None, (text, error))
calls.clear()
ical._resolve = lambda host, port: (calls.append(host) or ['93.184.216.34'] if len(calls) < 1 else ['10.0.0.9'])
ical.fetch('https://rebind.example/a.ics')
check('fetch() fragt den Namensdienst auch bei wechselnden Antworten nur einmal', len(calls) == 1, calls)
ical._fetch_pinned = real_fetch

# ---------- 3. Echte Verbindung zu einem lokalen TLS-Server ----------
print('\n== Verbindung: Zertifikat, Name, Weiterleitung, Groesse, Zeitgrenze (lokaler Server, kein Internet) ==')
key = ec.generate_private_key(ec.SECP256R1())
subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'kalender.test')])
now = datetime.datetime.utcnow()
cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=5)).not_valid_after(now + timedelta(days=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName('kalender.test')]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, content_commitment=False, key_encipherment=False,
                                     data_encipherment=False, key_agreement=False, crl_sign=False, encipher_only=False,
                                     decipher_only=False), critical=True)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256()))
workdir = tempfile.mkdtemp()
cert_file, key_file = os.path.join(workdir, 'cert.pem'), os.path.join(workdir, 'key.pem')
open(cert_file, 'wb').write(cert.public_bytes(serialization.Encoding.PEM))
open(key_file, 'wb').write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
ICS = (b'BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART;VALUE=DATE:' + (date.today() + timedelta(days=5)).strftime('%Y%m%d').encode()
       + b'\r\nDTEND;VALUE=DATE:' + (date.today() + timedelta(days=7)).strftime('%Y%m%d').encode() + b'\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n')
seen_requests, seen_sni = [], []


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, *args):
        pass

    def do_GET(self):
        seen_requests.append((self.path, self.headers.get('Host')))
        try:
            if self.path == '/ok.ics':
                self.send_response(200)
                self.send_header('Content-Length', str(len(ICS)))
                self.end_headers()
                self.wfile.write(ICS)
            elif self.path == '/redirect':
                self.send_response(302)
                self.send_header('Location', 'https://127.0.0.1/intern')
                self.send_header('Content-Length', '0')
                self.end_headers()
            elif self.path == '/missing':
                self.send_response(404)
                self.send_header('Content-Length', '0')
                self.end_headers()
            elif self.path == '/big.ics':
                self.send_response(200)
                self.send_header('Content-Length', str(ical.MAX_BYTES * 3))
                self.end_headers()
                for _ in range(48):
                    self.wfile.write(b'x' * 65536)
            elif self.path == '/short':      # kuendigt 100 Bytes an, schickt 10 und legt auf
                self.send_response(200)
                self.send_header('Content-Length', '100')
                self.end_headers()
                self.wfile.write(b'BEGIN:VCAL\n')
                self.wfile.flush()
                self.close_connection = True
            elif self.path == '/slow-body':
                self.send_response(200)
                self.send_header('Content-Length', '1000000')
                self.end_headers()
                for _ in range(100):
                    self.wfile.write(b'x')
                    self.wfile.flush()
                    time.sleep(0.3)
            elif self.path == '/slow-headers':
                for ch in b'HTTP/1.1 200 OK\r\nX-Langsam: ja\r\n':
                    self.wfile.write(bytes([ch]))
                    self.wfile.flush()
                    time.sleep(0.3)
        except (OSError, ssl.SSLError):
            pass


server_context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
server_context.load_cert_chain(cert_file, key_file)
server_context.sni_callback = lambda sock, name, ctx: seen_sni.append(name)
server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
server.socket = server_context.wrap_socket(server.socket, server_side=True)
port = server.server_address[1]
threading.Thread(target=server.serve_forever, daemon=True).start()
client_context = ssl.create_default_context(cafile=cert_file)

text, error = ical._fetch_pinned('kalender.test', ['127.0.0.1'], port, '/ok.ics', deadline=5, context=client_context)
check('Abruf ueber die festgelegte Adresse (127.0.0.1), Name kalender.test: Text kommt an', text == ICS.decode() and error is None, (text, error))
check('… Server sah TLS-Name (SNI) und Host-Kopfzeile des LINKS, nicht der IP',
      'kalender.test' in seen_sni and any(h and h.startswith('kalender.test') for _, h in seen_requests), (seen_sni, seen_requests))
text, error = ical._fetch_pinned('andere.test', ['127.0.0.1'], port, '/ok.ics', deadline=5, context=client_context)
check('Falscher Zertifikatsname (Link-Name passt nicht zum Zertifikat): Fehler, kein Text', text is None and 'SSLCertVerificationError' in (error or ''), error)
text, error = ical._fetch_pinned('kalender.test', ['127.0.0.1'], port, '/ok.ics', deadline=5, context=ssl.create_default_context())
check('Zertifikat nicht von einer vertrauten Stelle (Standard-Pruefung): Fehler', text is None and 'SSLCertVerificationError' in (error or ''), error)
text, error = ical._fetch_pinned('kalender.test', ['127.0.0.1'], port, '/redirect', deadline=5, context=client_context)
check('Weiterleitung wird NICHT verfolgt: klare Meldung', text is None and 'leitet weiter' in (error or ''), error)
check('… der interne Weiterleitungs-Ziel-Aufruf geschah nie (nur 1 Anfrage an /redirect)', [p for p, _ in seen_requests].count('/redirect') == 1
      and not [p for p, _ in seen_requests if p == '/intern'], seen_requests)
text, error = ical._fetch_pinned('kalender.test', ['127.0.0.1'], port, '/missing', deadline=5, context=client_context)
check('404: „Kalender nicht abrufbar (HTTP 404)“', error == 'Kalender nicht abrufbar (HTTP 404)', error)
t0 = time.monotonic()
text, error = ical._fetch_pinned('kalender.test', ['127.0.0.1'], port, '/big.ics', deadline=8, context=client_context)
check('Zu grosse Antwort (3 MB gegen Grenze 1 MB): „zu groß“, bricht frueh ab', text is None and error == 'Kalender ist zu groß', error)
text, error = ical._fetch_pinned('kalender.test', ['127.0.0.1'], port, '/short', deadline=5, context=client_context)
check('Abgeschnittene Antwort (100 Bytes angekuendigt, 10 geliefert): Fehler, nie als vollstaendig angenommen', text is None and 'unvollständig' in (error or ''), (text, error))
t0 = time.monotonic()
text, error = ical._fetch_pinned('kalender.test', ['127.0.0.1'], port, '/slow-body', deadline=2, context=client_context)
took = time.monotonic() - t0
check('Tropfenweise Antwort: nach der Zeitgrenze (2 s) hart getrennt', text is None and error == 'Kalender antwortet zu langsam' and took < 4.5, (error, round(took, 1)))
t0 = time.monotonic()
text, error = ical._fetch_pinned('kalender.test', ['127.0.0.1'], port, '/slow-headers', deadline=2, context=client_context)
took = time.monotonic() - t0
check('Tropfenweise Kopfzeilen: ebenfalls getrennt (nicht erst nach Minuten)', text is None and 'langsam' in (error or '') and took < 4.5, (error, round(took, 1)))
text, error = ical._fetch_pinned('kalender.test', ['::1', '127.0.0.1'], port, '/ok.ics', deadline=5, context=client_context)
check('Erste Adresse geht nicht (::1, Server nur auf IPv4): die naechste wird probiert', text == ICS.decode(), (text, error))
closed = socket.socket()
closed.bind(('127.0.0.1', 0))
closed_port = closed.getsockname()[1]
closed.close()
text, error = ical._fetch_pinned('kalender.test', ['127.0.0.1'], closed_port, '/ok.ics', deadline=5, context=client_context)
check('Niemand hoert zu: Fehler mit Typ, kein Absturz', text is None and error and error.startswith('Kalender nicht abrufbar ('), error)
check('Hoechstens 12 Anfragen am Server (keine Wiederholungs-Schleifen)', len(seen_requests) <= 12, len(seen_requests))
server.shutdown()

# ---------- 4. sync() ----------
print('\n== sync(): Tage eintragen, bei Fehler bleiben die alten stehen ==')
ical._resolve = lambda host, port: ['93.184.216.34']
with app.app_context():
    item = Equipment.query.filter_by(is_active=True).first()
    item.ical_import_url = 'https://kalender.example/a.ics'
    db.session.commit()
    item_id = item.id
    ical._fetch_pinned = lambda host, addresses, port, path, deadline=0, context=None: (ICS.decode(), None)
    count, error = ical.sync(db.session.get(Equipment, item_id))
    rows = EquipmentBlockedDate.query.filter_by(equipment_id=item_id, reason=ical.IMPORT_REASON).count()
    check('sync(): 2 belegte Tage importiert, Zeitstempel gesetzt', (count, error, rows) == (2, None, 2) and db.session.get(Equipment, item_id).ical_synced_at,
          (count, error, rows))
    ical._fetch_pinned = lambda host, addresses, port, path, deadline=0, context=None: (None, 'Kalender ist zu groß')
    count, error = ical.sync(db.session.get(Equipment, item_id))
    rows_after = EquipmentBlockedDate.query.filter_by(equipment_id=item_id, reason=ical.IMPORT_REASON).count()
    check('Fehler beim Abruf: Meldung kommt zurueck, die alten 2 Tage bleiben stehen', (count, error, rows_after) == (0, 'Kalender ist zu groß', 2),
          (count, error, rows_after))
    ical._resolve = lambda host, port: ['10.0.0.9']
    count, error = ical.sync(db.session.get(Equipment, item_id))
    check('Name zeigt jetzt auf eine interne Adresse: sync() lehnt ab (kein Abruf), alte Tage bleiben',
          (count, error) == (0, 'Diese Adresse ist nicht erlaubt') and EquipmentBlockedDate.query.filter_by(equipment_id=item_id, reason=ical.IMPORT_REASON).count() == 2)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
