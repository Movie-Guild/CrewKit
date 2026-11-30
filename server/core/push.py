"""Web-Push (2026-11-21): Hinweise aufs Handy oder den Rechner, auch wenn CrewKit nicht offen ist. FREIWILLIG (jede Person schaltet es je Geraet ein).

So laeuft es:
  1. Die Seite fragt GET /push/config (Oeffentlicher VAPID-Schluessel) und holt vom Browser ein Abo (PushManager.subscribe).
  2. POST /push/subscriptions speichert das Abo (Endpunkt + zwei Schluessel, verschluesselt; gesucht wird ueber endpoint_hash).
  3. create_notification() (core/notifications.py) ruft notify_push(): zu jeder passenden Glocke geht ein Hinweis an die Geraete der Person.
  4. Der Hinweis ist nach RFC 8291 (aes128gcm) verschluesselt und mit VAPID (RFC 8292, ES256) unterschrieben; er geht an den Hinweis-Dienst des
     Browsers (Google/FCM, Mozilla, Apple, Microsoft), der ihn nur weiterreicht. Der Dienst sieht Zeitpunkt und Laenge, nie den Inhalt.
Eigene Umsetzung mit `cryptography` (schon im Server), ohne weitere Pakete. Geprueft gegen das Beispiel aus RFC 8291 Abschnitt 5 (tools/push_check.py).

Datenschutz-Regeln:
  - Im Hinweis stehen nur die Ueberschrift der Glocke und das Ziel (Pfad) -- keine Namen, keine Texte (der Sperrbildschirm sieht es jeder).
  - Nur diese Glocken-Arten gehen raus: PUSH_TYPES. Alles andere bleibt in der Glocke.
  - Ohne VAPID_PRIVATE_KEY (Umgebung des Servers) ist Web-Push aus: enabled() ist False, es wird nichts gespeichert und nichts gesendet.
  - Der Server ruft nur Adressen bekannter Hinweis-Dienste auf (PUSH_HOSTS/PUSH_SUFFIXES, nur https, kein Port, kein Weiterleiten): sonst
    koennte jede angemeldete Person den Server zu beliebigen Adressen schicken lassen (SSRF).
  - Abos eines Kontos verschwinden mit dem Konto (core/account_deletion.py), beim Ausschalten/Abmelden (Oberflaeche), bei 404/410 des
    Dienstes, nach MAX_FAILURES Fehlern in Folge und nach PURGE_DAYS ohne Lebenszeichen (Nachtjob, wie CONTENT_DAYS der Ausleihen).
  - Das Senden laeuft in einem Hintergrund-Thread (kurze Wartezeit, SEND_TIMEOUT): eine Anfrage wird nie von einem langsamen Dienst aufgehalten.

Schluessel erzeugen: `python make_vapid_key.py` (im Ordner server/) gibt die Zeile VAPID_PRIVATE_KEY=... aus. Den Schluessel nie aendern: alle Abos hangen daran.
"""
import base64
import hashlib
import hmac
import json
import logging
import os
import re
import struct
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from urllib.parse import urlparse

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from config import db
from encryption import require_field_key
from models import EquipmentOwner, PushSubscription, User

log = logging.getLogger(__name__)

PUSH_TYPES = ('action', 'warning', 'saved_search')   # Glocken-Arten (create_notification notif_type), die als Hinweis rausgehen
GENERIC_BODY = 'Tippe zum Öffnen. Namen und Inhalte siehst du nur in CrewKit.'
PUSH_HOSTS = ('fcm.googleapis.com', 'updates.push.services.mozilla.com', 'web.push.apple.com')   # Chrome/Brave/Opera/Samsung, Firefox, Safari
PUSH_SUFFIXES = ('.notify.windows.com',)                                                        # Edge (WNS)
MAX_PER_ACCOUNT = 10        # Geraete je Konto; das aelteste faellt weg
MAX_FAILURES = 5            # Fehler in Folge (ohne 404/410), dann fliegt das Abo raus
PURGE_DAYS = 183            # ohne Lebenszeichen des Geraets (App-Start meldet sich): Abo weg -- wie CONTENT_DAYS der Ausleihen
MAX_PER_HOUR = 30           # Hinweise je Abo und Stunde (je Worker): Schutz vor Fluten
TTL_SECONDS = 86400         # der Dienst haelt einen nicht zustellbaren Hinweis hoechstens einen Tag
SEND_TIMEOUT = 8
SYNC = False                # Tests: im selben Thread senden und warten

_sent = {}                  # sub_id -> Zeitpunkte der letzten Hinweise (Fluten-Schutz)


# ---------- Schluessel ----------
def b64d(text):
    if not isinstance(text, str) or not re.fullmatch(r'[A-Za-z0-9_-]+={0,2}', text):
        raise ValueError('kein base64url')
    return base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))


def b64e(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode()


_key_cache = {}


def _vapid_key():
    """Privater VAPID-Schluessel aus der Umgebung (32 Byte, base64url) oder None. Wird je Wert nur einmal gelesen."""
    raw = os.getenv('VAPID_PRIVATE_KEY', '').strip()
    if raw not in _key_cache:
        try:
            data = b64d(raw) if raw else b''
            if raw and len(data) != 32:
                raise ValueError('Ein privater P-256-Schluessel hat genau 32 Byte')
            _key_cache[raw] = ec.derive_private_key(int.from_bytes(data, 'big'), ec.SECP256R1()) if raw else None
        except Exception:  # noqa: BLE001 -- falscher Schluessel = Web-Push aus, nie ein Absturz
            log.error('VAPID_PRIVATE_KEY ist ungueltig -- Web-Push bleibt aus')
            _key_cache[raw] = None
    return _key_cache[raw]


def enabled():
    return _vapid_key() is not None


def _public_bytes(private_key):
    return private_key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def public_key():
    """Oeffentlicher Schluessel (base64url, 65 Byte) fuer PushManager.subscribe({applicationServerKey}) -- oder None."""
    key = _vapid_key()
    return b64e(_public_bytes(key)) if key else None


def generate_private_key():
    """Neuer privater VAPID-Schluessel als base64url-Text (server/make_vapid_key.py)."""
    return b64e(ec.generate_private_key(ec.SECP256R1()).private_numbers().private_value.to_bytes(32, 'big'))


# ---------- Verschluesselung (RFC 8291, aes128gcm) ----------
def encrypt(plaintext, ua_public, auth_secret, sender_private=None, salt=None, record_size=4096):
    """Hinweis fuer EIN Geraet verschluesseln. ua_public = p256dh (65 Byte), auth_secret = auth (16 Byte). Rueckgabe: fertiger Anfrage-Koerper
    (Kopf mit Salz, Satzgroesse und Absender-Schluessel + ein verschluesselter Satz). Die Parameter sender_private/salt gibt es nur fuer das
    Beispiel aus dem RFC; sonst frisch und zufaellig."""
    if len(plaintext) > record_size - 18:
        raise ValueError('Hinweis zu lang')
    sender_private = sender_private or ec.generate_private_key(ec.SECP256R1())
    salt = salt or os.urandom(16)
    as_public = _public_bytes(sender_private)
    ua_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public)
    ecdh = sender_private.exchange(ec.ECDH(), ua_key)
    ikm = HKDF(algorithm=hashes.SHA256(), length=32, salt=auth_secret, info=b'WebPush: info\x00' + ua_public + as_public).derive(ecdh)
    cek = HKDF(algorithm=hashes.SHA256(), length=16, salt=salt, info=b'Content-Encoding: aes128gcm\x00').derive(ikm)
    nonce = HKDF(algorithm=hashes.SHA256(), length=12, salt=salt, info=b'Content-Encoding: nonce\x00').derive(ikm)
    ciphertext = AESGCM(cek).encrypt(nonce, plaintext + b'\x02', None)   # 0x02 = letzter Satz
    return salt + struct.pack('>IB', record_size, len(as_public)) + as_public + ciphertext


# ---------- VAPID (RFC 8292) ----------
def vapid_headers(endpoint, now=None):
    """Authorization-Kopf: ES256-JWT fuer den Ursprung des Dienstes (aud), 12 Stunden gueltig, Absender (sub) = unsere Adresse."""
    from payments.stripe_provider import FRONTEND_URL
    key = _vapid_key()
    u = urlparse(endpoint)
    claims = {'aud': f'{u.scheme}://{u.netloc}', 'exp': int((now or time.time()) + 12 * 3600),
              'sub': os.getenv('VAPID_SUBJECT') or FRONTEND_URL}
    head = b64e(json.dumps({'typ': 'JWT', 'alg': 'ES256'}, separators=(',', ':')).encode())
    signing_input = head + '.' + b64e(json.dumps(claims, separators=(',', ':')).encode())
    r, s = decode_dss_signature(key.sign(signing_input.encode(), ec.ECDSA(hashes.SHA256())))
    token = signing_input + '.' + b64e(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))
    return {'Authorization': f'vapid t={token}, k={public_key()}'}


# ---------- Abos ----------
def allowed_endpoint(url):
    """Nur https-Adressen bekannter Hinweis-Dienste, ohne Port, Anmeldedaten oder Fragment (Schutz vor SSRF)."""
    if not isinstance(url, str) or len(url) > 700 or not url.isascii() or re.search(r'[\s\\#]', url):
        return False
    try:
        u = urlparse(url)
        if u.scheme != 'https' or u.username or u.password or u.port not in (None, 443) or not u.hostname:
            return False
    except ValueError:
        return False
    host = u.hostname.lower()
    return host in PUSH_HOSTS or any(host.endswith(s) for s in PUSH_SUFFIXES)


def clean_subscription(data):
    """Prueft das Abo aus dem Browser (sub.toJSON()): Endpunkt, p256dh (Punkt auf der Kurve P-256) und auth (16 Byte). ValueError mit Text bei Fehlern."""
    if not isinstance(data, dict) or not isinstance(data.get('keys'), dict):
        raise ValueError('Ungültiges Abo')
    endpoint = data.get('endpoint')
    if not allowed_endpoint(endpoint):
        raise ValueError('Dieser Hinweis-Dienst wird nicht unterstützt')
    try:
        p256dh, auth = b64d(data['keys'].get('p256dh')), b64d(data['keys'].get('auth'))
        if len(p256dh) != 65 or len(auth) != 16:
            raise ValueError('Länge')
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), p256dh)   # liegt der Punkt wirklich auf der Kurve? (RFC 8291 Abschnitt 7)
    except Exception:  # noqa: BLE001
        raise ValueError('Ungültige Schlüssel im Abo') from None
    return endpoint, data['keys']['p256dh'], data['keys']['auth']


def endpoint_hash(endpoint):
    key = require_field_key().encode()
    return hmac.new(key, b'push-endpoint:' + endpoint.encode(), hashlib.sha256).hexdigest()


def device_label(user_agent):
    """Grobe Bezeichnung fuer die Geraete-Liste ("Chrome · Android"). Nie der volle User-Agent."""
    ua = (user_agent or '')[:300]
    browser = ('Firefox' if 'Firefox/' in ua else 'Edge' if 'Edg/' in ua else 'Opera' if 'OPR/' in ua else 'Samsung Internet' if 'SamsungBrowser' in ua
               else 'Chrome' if ('Chrome/' in ua or 'CriOS' in ua) else 'Safari' if 'Safari/' in ua else 'Browser')
    system = ('iPhone/iPad' if re.search('iPhone|iPad', ua) else 'Android' if 'Android' in ua else 'Windows' if 'Windows' in ua
              else 'Mac' if 'Macintosh' in ua else 'Linux' if 'Linux' in ua else '')
    return f'{browser} · {system}' if system else browser


def account_of(identity):
    """(Kontoart, Nummer) der angemeldeten Person; Admin-Konten sind Nutzerkonten."""
    return ('owner' if identity.get('role') == 'owner' else 'user'), identity.get('id')


def save_subscription(identity, data, user_agent=None):
    """Abo speichern oder (gleicher Endpunkt) dem angemeldeten Konto zuordnen: wer sich am selben Browser neu anmeldet, uebernimmt das Geraet."""
    endpoint, p256dh, auth = clean_subscription(data)
    kind, account_id = account_of(identity)
    now = datetime.utcnow()
    digest = endpoint_hash(endpoint)
    row = PushSubscription.query.filter_by(endpoint_hash=digest).first()
    created = row is None
    if created:
        row = PushSubscription(endpoint_hash=digest, created_at=now)
        db.session.add(row)
    row.account_type, row.account_id = kind, account_id
    row.endpoint, row.p256dh, row.auth = endpoint, p256dh, auth
    row.device_label = device_label(user_agent)
    row.last_seen_at, row.failures = now, 0
    db.session.flush()
    extra = (PushSubscription.query.filter_by(account_type=kind, account_id=account_id)
             .order_by(PushSubscription.last_seen_at.desc(), PushSubscription.id.desc()).offset(MAX_PER_ACCOUNT).all())
    for old in extra:
        db.session.delete(old)
    db.session.commit()
    return row, created


def remove_subscription(identity, endpoint=None, sub_id=None, everything=False):
    """Eigene Abos loeschen (ein Geraet per Endpunkt oder Nummer, oder alle). Rueckgabe: Anzahl."""
    kind, account_id = account_of(identity)
    query = PushSubscription.query.filter_by(account_type=kind, account_id=account_id)
    if not everything:
        if isinstance(endpoint, str) and endpoint:
            query = query.filter_by(endpoint_hash=endpoint_hash(endpoint))
        elif isinstance(sub_id, int) and not isinstance(sub_id, bool):
            query = query.filter_by(id=sub_id)
        else:
            return 0
    count = query.delete(synchronize_session=False)
    db.session.commit()
    return count


def own_subscriptions(identity):
    kind, account_id = account_of(identity)
    return PushSubscription.query.filter_by(account_type=kind, account_id=account_id).order_by(PushSubscription.created_at).all()


def purge_stale(today=None, log_fn=print):
    """Nachtjob: Geraete ohne Lebenszeichen seit PURGE_DAYS."""
    limit = (today or datetime.utcnow()) - timedelta(days=PURGE_DAYS)
    count = PushSubscription.query.filter(PushSubscription.last_seen_at < limit).delete(synchronize_session=False)
    db.session.commit()
    if count:
        log_fn(f'{count} alte Web-Push-Abos gelöscht')
    return count


# ---------- Senden ----------
def accounts_for(recipient_type, recipient_id):
    """Alle Anmelde-Konten, deren Glocke diese Benachrichtigung zeigt (siehe core/notifications.my_notification_filter):
    das Konto selbst und das verknuepfte Gegenstueck (Nutzer- und Anbieter-Konto derselben Person, gleiche E-Mail)."""
    out = {(recipient_type, recipient_id)}
    if recipient_type == 'user':
        person = User.query.get(recipient_id)
        if person is not None and person.email_hash:
            out |= {('owner', o.id) for o in EquipmentOwner.query.filter_by(email_hash=person.email_hash).all()}
    else:
        person = EquipmentOwner.query.get(recipient_id)
        if person is not None and person.email_hash:
            out |= {('user', u.id) for u in User.query.filter_by(email_hash=person.email_hash).all()}
    return out


def payload_for(title, url):
    """Nur Ueberschrift und Ziel (ein Pfad der eigenen Seite). Keine Namen, keine Texte."""
    path = url if isinstance(url, str) and url.startswith('/') and not url.startswith('//') else '/'
    return json.dumps({'title': str(title or 'CrewKit')[:80], 'body': GENERIC_BODY, 'url': path[:300]}, ensure_ascii=False, separators=(',', ':')).encode()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):   # noqa: D401 -- nie weiterleiten: ein Hinweis-Dienst darf uns nicht woandershin schicken
        return None


_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect)


def _send(endpoint, headers, body):
    """Eine HTTP-Anfrage an den Hinweis-Dienst. Rueckgabe: Statuscode (0 = keine Antwort). Eigene Funktion, damit Tests sie ersetzen koennen."""
    request = urllib.request.Request(endpoint, data=body, method='POST', headers=headers)
    try:
        with _opener.open(request, timeout=SEND_TIMEOUT) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except Exception:  # noqa: BLE001
        return 0


def deliver(jobs, payload):
    """jobs = [(Abo-Nr., Endpunkt, p256dh, auth)]. Rueckgabe: {Abo-Nr.: 'ok' | 'gone' (404/410: Abo ist tot) | 'error'}."""
    results = {}
    for sub_id, endpoint, p256dh, auth in jobs:
        if not allowed_endpoint(endpoint):   # Gegenprobe beim Senden: eine veraenderte Zeile in der DB darf den Server nie woandershin schicken
            results[sub_id] = 'gone'
            continue
        try:
            body = encrypt(payload, b64d(p256dh), b64d(auth))
            headers = {**vapid_headers(endpoint), 'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream',
                       'TTL': str(TTL_SECONDS), 'Urgency': 'normal'}
            code = _send(endpoint, headers, body)
        except Exception:  # noqa: BLE001
            log.exception('Web-Push: Hinweis konnte nicht vorbereitet werden (Abo %s)', sub_id)
            code = 0
        results[sub_id] = 'ok' if code in (200, 201, 202) else 'gone' if code in (404, 410) else 'error'
    return results


def apply_results(results, attempts=3):
    """Ergebnis eintragen (tote Abos weg, Fehler zaehlen, Erfolg merken). Im Hintergrund-Thread kann die Datenbank kurz gesperrt sein, weil die
    Anfrage, die den Hinweis angestossen hat, noch schreibt (SQLite, ein Schreiber): dann kurz warten und noch einmal."""
    from sqlalchemy.exc import OperationalError
    for attempt in range(attempts):
        try:
            now = datetime.utcnow()
            for sub_id, status in results.items():
                row = PushSubscription.query.get(sub_id)
                if row is None:
                    continue
                if status == 'ok':
                    row.last_success_at, row.failures = now, 0
                elif status == 'gone':
                    db.session.delete(row)
                else:
                    row.failures = (row.failures or 0) + 1
                    if row.failures >= MAX_FAILURES:
                        db.session.delete(row)
            db.session.commit()
            return True
        except OperationalError:
            db.session.rollback()
            if attempt + 1 < attempts:
                time.sleep(1.0)
    log.error('Web-Push: Ergebnis konnte nicht eingetragen werden (Datenbank gesperrt)')
    return False


def deliver_async(jobs, payload):
    """Im Hintergrund senden (nie die Anfrage aufhalten) und das Ergebnis eintragen. SYNC (nur Tests): im selben Thread UND in derselben
    Sitzung -- ein zweiter Schreiber waere gegen die Schreib-Sperre der eigenen Anfrage gelaufen."""
    from flask import current_app
    if SYNC:
        apply_results(deliver(jobs, payload))
        return
    app = current_app._get_current_object()

    def work():
        try:
            results = deliver(jobs, payload)
            with app.app_context():
                apply_results(results)
        except Exception:  # noqa: BLE001
            log.exception('Web-Push: Senden fehlgeschlagen')
        finally:
            try:
                with app.app_context():
                    db.session.remove()
            except Exception:  # noqa: BLE001
                pass

    threading.Thread(target=work, daemon=True, name='webpush').start()


def _jobs_for(subs):
    now = time.time()
    jobs = []
    for sub in subs:
        stamps = [t for t in _sent.get(sub.id, []) if now - t < 3600]
        if len(stamps) >= MAX_PER_HOUR:
            _sent[sub.id] = stamps
            continue
        stamps.append(now)
        _sent[sub.id] = stamps
        jobs.append((sub.id, sub.endpoint, sub.p256dh, sub.auth))
    return jobs


def notify_push(recipient_type, recipient_id, title, notif_type, action_url):
    """Von create_notification(): Hinweis an die Geraete der Person -- wenn Web-Push an ist, die Glocken-Art dazugehoert und es Geraete gibt.
    Darf nie etwas kaputt machen: Fehler stehen nur im Protokoll."""
    if notif_type not in PUSH_TYPES or not enabled():
        return 0
    try:
        with db.session.no_autoflush:
            targets = accounts_for(recipient_type, recipient_id)
            subs = PushSubscription.query.filter(
                db.or_(*[db.and_(PushSubscription.account_type == t, PushSubscription.account_id == i) for t, i in targets])).all()
            jobs = _jobs_for(subs)
        if jobs:
            deliver_async(jobs, payload_for(title, action_url))
        return len(jobs)
    except Exception:  # noqa: BLE001
        log.exception('Web-Push: Hinweis konnte nicht angestossen werden')
        return 0


def send_test(identity):
    """„Test senden“ in den Einstellungen: ein Hinweis an alle eigenen Geraete. Rueckgabe: Anzahl Geraete."""
    jobs = _jobs_for(own_subscriptions(identity))
    if jobs:
        deliver_async(jobs, json.dumps({'title': 'Test von CrewKit', 'body': 'So sehen Hinweise aus. Es klappt!', 'url': '/'},
                                       ensure_ascii=False, separators=(',', ':')).encode())
    return len(jobs)
