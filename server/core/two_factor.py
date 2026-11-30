"""Zwei-Faktor-Anmeldung per Authenticator-App (2026-10-20, CREWKIT_PROJEKTAUFBAU.md 27).

TOTP nach RFC 6238 (SHA-1, 6 Ziffern, 30 Sekunden) -- der Standard, den alle Apps koennen: Aegis, 2FAS, FreeOTP, KeePassXC,
Bitwarden, Google/Microsoft Authenticator. Selbst umgesetzt mit der Standard-Bibliothek (hmac/hashlib, ~20 Zeilen, gegen die
offiziellen Testwerte aus RFC 6238 Anhang B geprueft in tools/two_factor_check.py) statt eines weiteren Pakets; nur der
QR-Code kommt aus `segno` (BSD, reines Python, ohne Abhaengigkeiten).

Regeln:
- Pflicht fuer Admins: Login mit Passwort liefert erst ein Ticket; ohne eingerichtete App -> Einrichtung beim Login.
  Admin-Tokens tragen den Claim mfa=True (core/session_hooks.py weist Admin-Tokens ohne ab).
- Freiwillig fuer alle anderen (Einstellungen -> Sicherheit). Ausschalten nur mit Passwort + Code; Admins koennen nicht ausschalten.
- Ein Code gilt nur einmal (last_step), +/- 1 Schritt Toleranz fuer Uhren. Nach 10 Fehlversuchen 15 Minuten Pause.
- 10 Wiederherstellungs-Codes (einmalig, nur als HMAC gespeichert). Alles verloren -> Super-Admin setzt zurueck
  (/admin/2fa-reset) bzw. fuer das letzte Admin-Konto auf dem Server: reset_2fa.py.
"""
import base64
import hashlib
import hmac
import json
import secrets
import struct
import time
from datetime import datetime, timedelta
from urllib.parse import quote

from config import app, db
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from models import AccountTotp, EquipmentOwner, User

ISSUER = 'CrewKit'
STEP = 30
DIGITS = 6
TICKET_MAX_AGE = 300            # Sekunden zwischen Passwort und Code
SETUP_TICKET_MAX_AGE = 900      # Einrichtung: App erst installieren dauert laenger
MAX_FAILS = 10
FAIL_PAUSE = timedelta(minutes=15)
RECOVERY_COUNT = 10
# Einrichtung: derselbe Schluessel fuer 24 h (Nutzerfund 2026-10-21, iPhone). Vorher erzeugte jeder Login-Versuch einen
# neuen Schluessel -- wer zwischendurch die App oeffnete und neu anmelden musste, hatte in der App den alten: "falsche Zahlen".
PENDING_MAX_AGE = timedelta(hours=24)


# --- TOTP (RFC 4226 / 6238) ------------------------------------------------------------------

def new_secret():
    return base64.b32encode(secrets.token_bytes(20)).decode('ascii').rstrip('=')


def _key(secret):
    s = (secret or '').strip().replace(' ', '').upper()
    return base64.b32decode(s + '=' * (-len(s) % 8))


def hotp(key, counter, digits=DIGITS, digest=hashlib.sha1):
    mac = hmac.new(key, struct.pack('>Q', counter), digest).digest()
    offset = mac[-1] & 0x0F
    value = struct.unpack('>I', mac[offset:offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10 ** digits)).zfill(digits)


def code_at(secret, unix_time):
    return hotp(_key(secret), int(unix_time // STEP))


def matching_step(secret, code, now=None):
    """Zeitschritt, zu dem der Code passt (jetzt, davor, danach) -- sonst None."""
    # Nur Dezimalziffern, als ASCII: "１２３４５６" (Vollbreite, japanische Tastatur) und arabische Ziffern zaehlen als ihre Zahl; Hochzahlen ("²", isdigit
    # aber keine Ziffer) fallen weg. Vorher blieben sie im Text und compare_digest warf bei Nicht-ASCII einen TypeError (500) -- F198.
    code = ''.join(str(int(ch)) for ch in str(code or '') if ch.isdecimal())
    if len(code) != DIGITS or not secret:
        return None
    base = int((time.time() if now is None else now) // STEP)
    key = _key(secret)
    for step in (base, base - 1, base + 1):
        if hmac.compare_digest(hotp(key, step), code):
            return step
    return None


def otpauth_uri(secret, label):
    return (f'otpauth://totp/{quote(ISSUER)}:{quote(label)}?secret={secret}&issuer={quote(ISSUER)}'
            f'&algorithm=SHA1&digits={DIGITS}&period={STEP}')


def qr_data_uri(uri):
    import segno
    # border=4: Ruhezone nach QR-Norm; mit 2 Modulen erkannten manche Scanner den Code nicht
    return segno.make(uri, error='m').svg_data_uri(scale=6, border=4, dark='#000000', light='#ffffff')


# --- Wiederherstellungs-Codes ------------------------------------------------------------------

def _norm_recovery(code):
    return ''.join(ch for ch in str(code or '').lower() if ch.isalnum())


def _hash_recovery(code):
    return hmac.new(app.config['JWT_SECRET_KEY'].encode(), _norm_recovery(code).encode(), hashlib.sha256).hexdigest()


def new_recovery_codes(row):
    alphabet = 'abcdefghjkmnpqrstuvwxyz23456789'   # ohne 0/o/1/l/i
    codes = [''.join(secrets.choice(alphabet) for _ in range(4)) + '-' + ''.join(secrets.choice(alphabet) for _ in range(4))
             for _ in range(RECOVERY_COUNT)]
    row.recovery_hashes = json.dumps([_hash_recovery(c) for c in codes])
    return codes


def recovery_left(row):
    try:
        return len(json.loads(row.recovery_hashes or '[]'))
    except ValueError:
        return 0


def _use_recovery(row, code):
    if len(_norm_recovery(code)) != 8:
        return False
    try:
        hashes = json.loads(row.recovery_hashes or '[]')
    except ValueError:
        return False
    h = _hash_recovery(code)
    for stored in hashes:
        if hmac.compare_digest(stored, h):
            hashes.remove(stored)
            row.recovery_hashes = json.dumps(hashes)
            return True
    return False


# --- Konto <-> Zeile -----------------------------------------------------------------------------

def kind_of(role):
    return 'owner' if role == 'owner' else 'user'


def row_for(kind, account_id, create=False):
    row = AccountTotp.query.filter_by(account_type=kind, account_id=account_id).first()
    if row is None and create:
        row = AccountTotp(account_type=kind, account_id=account_id, failed_count=0)
        db.session.add(row)
    return row


def is_enabled(kind, account_id):
    row = row_for(kind, account_id)
    return bool(row and row.enabled_at and row.secret)


def is_required(account, kind):
    return kind == 'user' and bool(getattr(account, 'is_admin', False))


def label_for(account):
    return account.email or f'{account.firstName or ""} {account.lastName or ""}'.strip() or 'Konto'


def start_setup(row, account, fresh=False):
    """Geheimnis vormerken (aktiv erst nach bestaetigtem Code). Gibt die Daten fuer die App zurueck.
    Ein vorgemerktes Geheimnis bleibt 24 h gleich (auch ueber neue Logins), ausser fresh=True ("Neuen Schluessel")."""
    now = datetime.utcnow()
    reuse = (not fresh and row.pending_secret and row.pending_at and now - row.pending_at < PENDING_MAX_AGE)
    if not reuse:
        row.pending_secret, row.pending_at = new_secret(), now
    uri = otpauth_uri(row.pending_secret, label_for(account))
    return {'secret': row.pending_secret, 'otpauth_uri': uri, 'qr': qr_data_uri(uri), 'reused': bool(reuse),
            'server_time': int(time.time() * 1000)}   # Uhr-Vergleich im Browser: falsche Handy-Uhr = falsche Codes


def check_code(row, code, allow_recovery=True, pending=False, now=None):
    """(ok, fehlertext). Zaehlt Fehlversuche, sperrt 15 Min. nach 10. Erfolg setzt last_step bzw. verbraucht den Code."""
    now_dt = datetime.utcnow()
    if row.failed_count >= MAX_FAILS and row.failed_at and now_dt - row.failed_at < FAIL_PAUSE:
        return False, 'Zu viele falsche Codes. Bitte warte 15 Minuten.'
    secret = row.pending_secret if pending else row.secret
    step = matching_step(secret, code, now)
    ok = False
    if step is not None:
        if row.last_step is not None and step <= row.last_step and not pending:
            return False, 'Dieser Code wurde schon benutzt. Bitte warte auf den nächsten.'
        row.last_step, ok = step, True
    elif allow_recovery and not pending and _use_recovery(row, code):
        ok = True
    if ok:
        row.failed_count, row.failed_at = 0, None
        return True, None
    row.failed_count = (0 if row.failed_at and now_dt - row.failed_at >= FAIL_PAUSE else row.failed_count or 0) + 1
    row.failed_at = now_dt
    if pending:   # Einrichtung: es gibt noch keine Wiederherstellungs-Codes; Tipps zeigt die Seite
        return False, 'Code stimmt nicht.'
    if not allow_recovery:
        return False, 'Code stimmt nicht. Nimm den aktuellen Code aus deiner App.'
    return False, 'Code stimmt nicht. Nimm den aktuellen Code aus deiner App (oder einen Wiederherstellungs-Code).'


def activate(row):
    """Vorgemerktes Geheimnis aktiv schalten, neue Wiederherstellungs-Codes zurueckgeben."""
    row.secret, row.pending_secret, row.pending_at = row.pending_secret, None, None
    row.enabled_at = datetime.utcnow()
    return new_recovery_codes(row)


# --- Ticket zwischen Passwort und Code ---------------------------------------------------------

def _serializer():
    return URLSafeTimedSerializer(app.config['JWT_SECRET_KEY'], salt='crewkit-2fa-login')


def _pw_tag(account):
    return hashlib.sha256((account._password_hash or '').encode()).hexdigest()[:16]


def make_ticket(kind, account, setup=False):
    return _serializer().dumps({'k': kind, 'i': account.id, 'p': _pw_tag(account), 's': bool(setup)})


def read_ticket(ticket, setup=False):
    """(konto, kind) oder (None, fehlertext). Ticket ist 5 Minuten (Einrichtung 15) gueltig und an das aktuelle Passwort gebunden."""
    try:
        data = _serializer().loads(str(ticket or ''), max_age=SETUP_TICKET_MAX_AGE if setup else TICKET_MAX_AGE)
    except SignatureExpired:
        return None, 'Zu viel Zeit vergangen. Bitte melde dich neu an.'
    except BadSignature:
        return None, 'Bitte melde dich neu an.'
    if bool(data.get('s')) != setup:
        return None, 'Bitte melde dich neu an.'
    Model = EquipmentOwner if data.get('k') == 'owner' else User
    account = Model.query.get(data.get('i'))
    if account is None or getattr(account, 'anonymized_at', None) or _pw_tag(account) != data.get('p'):
        return None, 'Bitte melde dich neu an.'
    return (account, data['k']), None


def login_gate(account, kind):
    """Nach richtigem Passwort: None = sofort einloggen; sonst Antwort fuer Schritt 2 (Code bzw. Einrichtung)."""
    if is_enabled(kind, account.id):
        return {'totp_required': True, 'ticket': make_ticket(kind, account)}
    if is_required(account, kind):
        return {'totp_setup_required': True, 'ticket': make_ticket(kind, account, setup=True)}
    return None
