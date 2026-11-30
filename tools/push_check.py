#!/usr/bin/env python3
"""Web-Push (21.11.2026, core/push.py, routes/push.py): Verschluesselung gegen das Beispiel aus RFC 8291, VAPID-Unterschrift, Pruefung der Adressen
(SSRF), Abos speichern/loeschen, Hinweise aus der Glocke (nur Ueberschrift + Ziel), Fehlerbehandlung, Datenschutz.
Kein Netz: der echte HTTP-Aufruf (core.push._send) wird durch eine Attrappe ersetzt.
NUR LOKAL. Sichert die Datenbank vorher und stellt sie danach wieder her (auch nach einem Absturz).

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/push_check.py
"""
import atexit
import json
import os
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db'):
    sys.exit('Nur lokal im Ordner EquipMe/server/ ausfuehren.')
_backup_path = os.path.join(tempfile.mkdtemp(), 'app_backup.db')
with sqlite3.connect('instance/app.db') as _src, sqlite3.connect(_backup_path) as _bak:
    _src.backup(_bak)


def _restore():
    with sqlite3.connect(_backup_path) as _bak, sqlite3.connect('instance/app.db') as _dst:
        _bak.backup(_dst)
    print('Lokale Datenbank wieder auf den Stand vor dem Test zurueckgesetzt.')


atexit.register(_restore)

from app import app, db  # noqa: E402
from config import limiter  # noqa: E402
from core import maintenance, push  # noqa: E402
from core.notifications import create_notification  # noqa: E402
from cryptography.hazmat.primitives import hashes  # noqa: E402
from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature  # noqa: E402
from cryptography.hazmat.primitives.ciphers.aead import AESGCM  # noqa: E402
from cryptography.hazmat.primitives.kdf.hkdf import HKDF  # noqa: E402
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat  # noqa: E402
from flask_jwt_extended import create_access_token, get_csrf_token  # noqa: E402
from models import EquipmentOwner, PushSubscription, User  # noqa: E402

limiter.enabled = False
results = []


def decrypt(body, ua_private, auth_secret):
    """Gegenstueck zu push.encrypt (nur hier, nicht im Server): was der Browser mit seinem privaten Schluessel macht."""
    salt, idlen = body[:16], body[20]
    as_public, ciphertext = body[21:21 + idlen], body[21 + idlen:]
    ua_public = push._public_bytes(ua_private)
    ecdh = ua_private.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_public))
    ikm = HKDF(algorithm=hashes.SHA256(), length=32, salt=auth_secret, info=b'WebPush: info\x00' + ua_public + as_public).derive(ecdh)
    cek = HKDF(algorithm=hashes.SHA256(), length=16, salt=salt, info=b'Content-Encoding: aes128gcm\x00').derive(ikm)
    nonce = HKDF(algorithm=hashes.SHA256(), length=12, salt=salt, info=b'Content-Encoding: nonce\x00').derive(ikm)
    plain = AESGCM(cek).decrypt(nonce, ciphertext, None)
    if not plain.endswith(b'\x02'):
        raise ValueError('kein letzter Satz')
    return plain[:-1]





def check(label, cond, detail=''):
    results.append(bool(cond))
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def client(role, pid):
    c = app.test_client()
    with app.app_context():
        tok = create_access_token(identity={'id': pid, 'role': role, 'is_super_admin': False},
                                  additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': True})
        h = {'X-CSRF-TOKEN': get_csrf_token(tok)}
    c.set_cookie('access_token_cookie', tok)
    return c, h


def call(c, method, url, **kw):
    """Wie live: unbehandelter Fehler = 500 (statt Absturz des Tests)."""
    try:
        return getattr(c, method)(url, **kw)
    except Exception as exc:  # noqa: BLE001
        with app.app_context():
            db.session.rollback()

        class R:
            status_code, json = 500, {'error': type(exc).__name__}
            headers = {}

            def get_data(self, as_text=True):
                return ''
        return R()


def body(r):
    try:
        return r.json or {}
    except Exception:  # noqa: BLE001
        return {}


max_, mh = client('owner', 1)
anna, ah = client('user', 2)
Kira, kh = client('user', 7)
guest = app.test_client()
ANNA, KIRA, SARA = 2, 7, 12
UA = 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36'

# ---- Attrappe fuer den Hinweis-Dienst ----
SENT = []
CODE = [201]


def fake_send(endpoint, headers, data):
    SENT.append({'endpoint': endpoint, 'headers': headers, 'body': data})
    if isinstance(CODE[0], Exception):
        raise CODE[0]
    return CODE[0]


push._send = fake_send
push.SYNC = True
KEY = push.generate_private_key()
os.environ['VAPID_PRIVATE_KEY'] = KEY


def new_keys():
    priv = ec.generate_private_key(ec.SECP256R1())
    return priv, priv.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint), os.urandom(16)


N = [0]


def make_sub(host='https://fcm.googleapis.com/fcm/send/'):
    """Abo wie es der Browser liefert (sub.toJSON()) + sein privater Schluessel und auth, damit der Test entschluesseln kann."""
    N[0] += 1
    priv, pub, auth = new_keys()
    return ({'endpoint': f'{host}t{N[0]}-{os.urandom(4).hex()}', 'keys': {'p256dh': push.b64e(pub), 'auth': push.b64e(auth)}}, priv, auth)


def subscribe(c, h, sub, ua=UA):
    return call(c, 'post', '/push/subscriptions', json=sub, headers={**h, 'User-Agent': ua})


def rows(**kw):
    with app.app_context():
        return PushSubscription.query.filter_by(**kw).all()


def bell(recipient_id, rtype, title='Anfrage angenommen', text='Max hat deine Anfrage für „Kamera“ zugesagt.', ntype='action', url='/handle/agreements/5'):
    with app.app_context():
        create_notification(recipient_id, rtype, title, text, notif_type=ntype, action_url=url)
        db.session.commit()


def reset():
    SENT.clear()
    push._sent.clear()
    CODE[0] = 201


def clear_subs():
    with app.app_context():
        PushSubscription.query.delete()
        db.session.commit()


# ==================================================================================================================
print('\n== Verschluesselung (RFC 8291) ==')
RFC_BODY = ('DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27ml'
            'mlMoZIIgDll6e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPT'
            'pK4Mqgkf1CXztLVBSt2Ks3oZwbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN')
AUTH = push.b64d('BTBZMqHH6r4Tts7J_aSIgg')
UA_PRIV = ec.derive_private_key(int.from_bytes(push.b64d('q1dXpw3UpT5VOmu_cf_v6ih07Aems3njxI-JWgLcM94'), 'big'), ec.SECP256R1())
AS_PRIV = ec.derive_private_key(int.from_bytes(push.b64d('yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw'), 'big'), ec.SECP256R1())
UA_PUB = UA_PRIV.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
rfc = push.b64d(RFC_BODY)
text = b'When I grow up, I want to be a watermelon'
mine = push.encrypt(text, UA_PUB, AUTH, sender_private=AS_PRIV, salt=rfc[:16])
check('Beispiel aus RFC 8291 Abschnitt 5: unsere Verschluesselung ergibt Byte fuer Byte denselben Koerper', mine == rfc, (len(mine), len(rfc)))
check('... und die Entschluesselung des RFC-Koerpers ergibt den Klartext', decrypt(rfc, UA_PRIV, AUTH) == text)
check('Kopf: Salz 16 Byte, Satzgroesse 4096, Schluessel-Laenge 65', rfc[16:20] == b'\x00\x00\x10\x00' and rfc[20] == 65 and mine[20] == 65)
for n in (0, 1, 100, 1000, 4078):
    priv, pub, auth = new_keys()
    data = os.urandom(n)
    check(f'Rundlauf mit zufaelligen Schluesseln, {n} Byte', decrypt(push.encrypt(data, pub, auth), priv, auth) == data)
priv, pub, auth = new_keys()
try:
    push.encrypt(b'x' * 4079, pub, auth)
    check('4079 Byte sind zu lang (ValueError)', False)
except ValueError:
    check('4079 Byte sind zu lang (ValueError)', True)
a, b = push.encrypt(b'gleich', pub, auth), push.encrypt(b'gleich', pub, auth)
check('Jede Verschluesselung ist anders (frisches Salz und Schluessel)', a != b)
bad = bytearray(a)
bad[-3] ^= 1
try:
    decrypt(bytes(bad), priv, auth)
    check('Veraenderter Koerper wird nicht entschluesselt', False)
except Exception:  # noqa: BLE001
    check('Veraenderter Koerper wird nicht entschluesselt', True)
try:
    decrypt(a, priv, os.urandom(16))
    check('Falsches auth-Geheimnis geht nicht', False)
except Exception:  # noqa: BLE001
    check('Falsches auth-Geheimnis geht nicht', True)
try:
    push.encrypt(b'x', b'\x04' + os.urandom(64), auth)
    check('Punkt nicht auf der Kurve wird abgelehnt', False)
except Exception:  # noqa: BLE001
    check('Punkt nicht auf der Kurve wird abgelehnt', True)

# ==================================================================================================================
print('\n== VAPID (RFC 8292) ==')
check('Schluessel gesetzt: Web-Push ist an', push.enabled() and bool(push.public_key()))
pub = push.b64d(push.public_key())
check('Oeffentlicher Schluessel: 65 Byte, unkomprimiert (0x04)', len(pub) == 65 and pub[0] == 4)
hdr = push.vapid_headers('https://fcm.googleapis.com/fcm/send/abc')['Authorization']
check('Kopf: "vapid t=<JWT>, k=<Schluessel>"', hdr.startswith('vapid t=') and hdr.endswith(', k=' + push.public_key()), hdr[:60])
jwt = hdr[len('vapid t='):].split(', k=')[0]
head_b64, claims_b64, sig_b64 = jwt.split('.')
head, claims = json.loads(push.b64d(head_b64)), json.loads(push.b64d(claims_b64))
check('JWT-Kopf: ES256', head == {'typ': 'JWT', 'alg': 'ES256'}, head)
check('JWT: aud = Ursprung des Dienstes', claims['aud'] == 'https://fcm.googleapis.com', claims)
check('JWT: exp in der Zukunft, hoechstens 24 Stunden (RFC 8292)', time.time() < claims['exp'] <= time.time() + 24 * 3600, claims['exp'])
check('JWT: sub ist eine https- oder mailto-Adresse', claims['sub'].startswith(('https://', 'mailto:')), claims['sub'])
sig = push.b64d(sig_b64)
check('Unterschrift: 64 Byte (r + s)', len(sig) == 64)
pubkey = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), pub)
der = encode_dss_signature(int.from_bytes(sig[:32], 'big'), int.from_bytes(sig[32:], 'big'))
try:
    pubkey.verify(der, f'{head_b64}.{claims_b64}'.encode(), ec.ECDSA(hashes.SHA256()))
    check('Unterschrift stimmt mit dem oeffentlichen Schluessel', True)
except Exception as exc:  # noqa: BLE001
    check('Unterschrift stimmt mit dem oeffentlichen Schluessel', False, exc)
try:
    pubkey.verify(der, f'{head_b64}.{push.b64e(b"{}")}'.encode(), ec.ECDSA(hashes.SHA256()))
    check('Veraenderte Angaben passen nicht zur Unterschrift', False)
except Exception:  # noqa: BLE001
    check('Veraenderte Angaben passen nicht zur Unterschrift', True)
hdr2 = push.vapid_headers('https://updates.push.services.mozilla.com/wpush/v2/abc')['Authorization']
check('aud folgt dem Dienst (Mozilla)', json.loads(push.b64d(hdr2[len('vapid t='):].split('.')[1]))['aud'] == 'https://updates.push.services.mozilla.com')
check('Zwei Schluessel sind verschieden', push.generate_private_key() != push.generate_private_key())
os.environ.pop('VAPID_PRIVATE_KEY')
check('Ohne VAPID_PRIVATE_KEY: Web-Push aus, kein oeffentlicher Schluessel', not push.enabled() and push.public_key() is None)
os.environ['VAPID_PRIVATE_KEY'] = 'das-ist-kein-schluessel'
check('Ungueltiger Schluessel: Web-Push aus, kein Absturz', not push.enabled())
os.environ['VAPID_PRIVATE_KEY'] = push.b64e(b'\x00' * 32)
check('Schluessel null (kein gueltiger Skalar): Web-Push aus', not push.enabled())
os.environ['VAPID_PRIVATE_KEY'] = KEY

# ==================================================================================================================
print('\n== Adressen der Hinweis-Dienste (Schutz vor SSRF) ==')
for url in ('https://fcm.googleapis.com/fcm/send/abc', 'https://updates.push.services.mozilla.com/wpush/v2/abc', 'https://web.push.apple.com/QAbc',
            'https://wns2-par02p.notify.windows.com/w/?token=abc', 'https://fcm.googleapis.com:443/fcm/send/abc'):
    check(f'erlaubt: {url[:48]}', push.allowed_endpoint(url))
for url in ('http://fcm.googleapis.com/fcm/send/abc', 'https://evil.example/x', 'https://fcm.googleapis.com.evil.example/x', 'https://x.fcm.googleapis.com/x',
            'https://googleapis.com/x', 'https://notify.windows.com/x', 'https://evilnotify.windows.com/x', 'https://user:pw@fcm.googleapis.com/x',
            'https://fcm.googleapis.com:8443/x', 'https://127.0.0.1/x', 'https://[::1]/x', 'https://localhost/x', 'https://169.254.169.254/latest',
            'https://fcm.googleapis.com/x y', 'https://fcm.googleapis.com/x#frag', 'https://fcm.googleapis.com\\@evil.example/x',
            'https://fcm.googleapis.com/' + 'a' * 800, 'https://fcm.googleapis.cöm/x', 'ftp://fcm.googleapis.com/x', '', 'fcm.googleapis.com'):
    check(f'abgelehnt: {url[:48]!r}', not push.allowed_endpoint(url))
for bad in (None, 123, ['https://fcm.googleapis.com/x'], {'a': 1}, True):
    check(f'abgelehnt (kein Text): {bad!r}', not push.allowed_endpoint(bad))
check('Nie weiterleiten: der Opener folgt keiner Weiterleitung', push._NoRedirect().redirect_request(None, None, 302, 'Found', {}, 'https://evil.example/') is None)

# ==================================================================================================================
print('\n== Weg: anmelden, speichern, loeschen ==')
clear_subs()
check('Gast: /push/config -> 401', guest.get('/push/config').status_code == 401)
check('Gast: Abo speichern -> 401', guest.post('/push/subscriptions', json={}).status_code == 401)
check('Gast: /my/push -> 401', guest.get('/my/push').status_code == 401)
r = call(anna, 'get', '/push/config')
check('Angemeldet: enabled + oeffentlicher Schluessel, nie zwischengespeichert', body(r).get('enabled') is True and body(r).get('public_key') == push.public_key()
      and r.headers.get('Cache-Control') == 'no-store', (r.status_code, body(r)))
check('Der private Schluessel steht in keiner Antwort', KEY not in json.dumps(body(r)))
os.environ.pop('VAPID_PRIVATE_KEY')
r = call(anna, 'get', '/push/config')
check('Ohne Schluessel auf dem Server: enabled false, kein Schluessel', body(r).get('enabled') is False and body(r).get('public_key') is None, body(r))
sub0, _, _ = make_sub()
r = subscribe(anna, ah, sub0)
check('Ohne Schluessel auf dem Server: Abo speichern -> 503, nichts gespeichert', r.status_code == 503 and not rows(), (r.status_code, len(rows())))
check('Ohne Schluessel: Test-Hinweis -> 503', call(anna, 'post', '/push/test', headers=ah).status_code == 503)
os.environ['VAPID_PRIVATE_KEY'] = KEY

sub1, priv1, auth1 = make_sub()
r = subscribe(anna, ah, sub1)
d = body(r)
check('Abo speichern -> 201 mit Nummer und grober Geraete-Bezeichnung', r.status_code == 201 and d.get('id') and d.get('device_label') == 'Chrome · Android', (r.status_code, d))
check('Antwort enthaelt weder Endpunkt noch Schluessel', not any(x in json.dumps(d) for x in ('endpoint', 'fcm.googleapis', sub1['keys']['p256dh'], sub1['keys']['auth'])), d)
r2 = subscribe(anna, ah, sub1)
check('Dasselbe Abo nochmal -> 200, keine zweite Zeile', r2.status_code == 200 and body(r2).get('id') == d['id'] and len(rows(account_type='user', account_id=ANNA)) == 1,
      (r2.status_code, len(rows())))
with sqlite3.connect('instance/app.db') as conn:
    raw = conn.execute('SELECT endpoint, p256dh, auth, endpoint_hash FROM push_subscriptions').fetchall()
check('In der Datenbank: Endpunkt und Schluessel nur verschluesselt', raw and all('googleapis' not in str(v) and sub1['keys']['auth'] not in str(v) for row in raw for v in row[:3]),
      raw[:1])
check('... Suche ueber den Hash (64 Hex-Zeichen), nicht ueber den Endpunkt', raw and len(raw[0][3]) == 64 and raw[0][3] == push.endpoint_hash(sub1['endpoint']))
with app.app_context():
    row = PushSubscription.query.first()
    check('... beim Lesen kommt der Klartext zurueck', row.endpoint == sub1['endpoint'] and row.p256dh == sub1['keys']['p256dh'])
    check('... und to_dict() gibt nichts davon heraus', not any(k in row.to_dict() for k in ('endpoint', 'p256dh', 'auth', 'endpoint_hash')), row.to_dict().keys())
r = call(anna, 'get', '/my/push')
check('/my/push: eigene Geraete ohne Endpunkt und Schluessel', r.status_code == 200 and len(body(r).get('devices', [])) == 1 and 'endpoint' not in json.dumps(body(r))
      and 'p256dh' not in json.dumps(body(r)), body(r))
check('/my/push: Kira sieht Annas Geraet nicht', body(call(Kira, 'get', '/my/push')).get('devices') == [])
r = subscribe(Kira, kh, sub1)
check('Dasselbe Geraet bei einer anderen Anmeldung: wechselt das Konto (wer sich am Browser neu anmeldet, uebernimmt es)',
      r.status_code == 200 and len(rows(account_type='user', account_id=KIRA)) == 1 and not rows(account_type='user', account_id=ANNA), (r.status_code, len(rows())))
r = subscribe(max_, mh, make_sub()[0])
check('Anbieter-Konto speichert als "owner" (Nummern ueberschneiden sich nicht)', r.status_code == 201 and len(rows(account_type='owner', account_id=1)) == 1, r.status_code)

print('\n-- ungueltige Abos')
good, _, _ = make_sub()
variants = {
    'Gast-Adresse': {**good, 'endpoint': 'https://evil.example/x'},
    'http statt https': {**good, 'endpoint': 'http://fcm.googleapis.com/fcm/send/x'},
    'ohne Endpunkt': {'keys': good['keys']},
    'Endpunkt als Zahl': {**good, 'endpoint': 5},
    'ohne keys': {'endpoint': good['endpoint']},
    'keys als Liste': {**good, 'keys': ['a', 'b']},
    'p256dh zu kurz': {**good, 'keys': {**good['keys'], 'p256dh': push.b64e(b'\x04' * 10)}},
    'p256dh nicht auf der Kurve': {**good, 'keys': {**good['keys'], 'p256dh': push.b64e(b'\x04' + os.urandom(64))}},
    'p256dh kein base64': {**good, 'keys': {**good['keys'], 'p256dh': '!!!' + good['keys']['p256dh']}},
    'auth zu kurz': {**good, 'keys': {**good['keys'], 'auth': push.b64e(os.urandom(15))}},
    'auth als Zahl': {**good, 'keys': {**good['keys'], 'auth': 12345}},
    'auth fehlt': {**good, 'keys': {'p256dh': good['keys']['p256dh']}},
    'Endpunkt als Liste': {**good, 'endpoint': [good['endpoint']]},
}
before = len(rows())
for label_, payload in variants.items():
    r = subscribe(anna, ah, payload)
    check(f'400: {label_}', r.status_code == 400, (r.status_code, body(r)))
for bad in ([], 'text', 5, None):
    r = call(anna, 'post', '/push/subscriptions', json=bad, headers=ah)
    check(f'400: Koerper {bad!r}', r.status_code == 400, r.status_code)
r = call(anna, 'post', '/push/subscriptions', data='kein json', headers={**ah, 'Content-Type': 'application/json'})
check('400: kein JSON', r.status_code == 400, r.status_code)
check('Nichts davon wurde gespeichert', len(rows()) == before, (before, len(rows())))
r = call(anna, 'post', '/push/subscriptions', json=good)
check('Ohne CSRF-Kopf: abgelehnt', r.status_code in (400, 401, 403, 422) and len(rows()) == before, r.status_code)

print('\n-- Grenze je Konto und Loeschen')
clear_subs()
ids = []
for _ in range(12):
    r = subscribe(anna, ah, make_sub()[0])
    ids.append(body(r).get('id'))
mine_ = rows(account_type='user', account_id=ANNA)
check('Hoechstens 10 Geraete je Konto', len(mine_) == push.MAX_PER_ACCOUNT, len(mine_))
check('... das aelteste faellt weg, die neuesten bleiben', {x.id for x in mine_} == set(ids[-10:]), ([x.id for x in mine_], ids))
one = rows(account_type='user', account_id=ANNA)[0]
with app.app_context():
    ep = PushSubscription.query.get(one.id).endpoint
r = call(anna, 'delete', '/push/subscriptions', json={'endpoint': ep}, headers=ah)
check('Loeschen per Endpunkt (dieses Geraet) -> 1', r.status_code == 200 and body(r).get('removed') == 1 and len(rows(account_type='user', account_id=ANNA)) == 9, body(r))
sub_k, _, _ = make_sub()
subscribe(Kira, kh, sub_k)
Kira_id = rows(account_type='user', account_id=KIRA)[0].id
r = call(anna, 'delete', '/push/subscriptions', json={'id': Kira_id}, headers=ah)
check('Ein fremdes Geraet laesst sich nicht loeschen (removed 0)', body(r).get('removed') == 0 and rows(account_type='user', account_id=KIRA), body(r))
r = call(anna, 'delete', '/push/subscriptions', json={'endpoint': sub_k['endpoint']}, headers=ah)
check('... auch nicht ueber dessen Endpunkt', body(r).get('removed') == 0 and rows(account_type='user', account_id=KIRA), body(r))
r = call(anna, 'delete', '/push/subscriptions', json={'id': rows(account_type='user', account_id=ANNA)[0].id}, headers=ah)
check('Loeschen per Nummer (eigenes Geraet) -> 1', body(r).get('removed') == 1 and len(rows(account_type='user', account_id=ANNA)) == 8, body(r))
for bad in ({'id': True}, {'id': 'x'}, {'endpoint': 5}, {}):
    r = call(anna, 'delete', '/push/subscriptions', json=bad, headers=ah)
    check(f'Loeschen mit {bad!r}: nichts passiert (removed 0)', r.status_code == 200 and body(r).get('removed') == 0 and len(rows(account_type='user', account_id=ANNA)) == 8,
          (r.status_code, body(r)))
check('Loeschen ohne Objekt -> 400', call(anna, 'delete', '/push/subscriptions', json=[1], headers=ah).status_code == 400)
r = call(anna, 'delete', '/push/subscriptions', json={'all': True}, headers=ah)
check('Alle eigenen Geraete abschalten', body(r).get('removed') == 8 and not rows(account_type='user', account_id=ANNA) and rows(account_type='user', account_id=KIRA), body(r))
r = call(anna, 'delete', '/push/subscriptions', json={'all': 'ja'}, headers=ah)
check('"all" gilt nur bei true (nicht bei Text)', body(r).get('removed') == 0)

# ==================================================================================================================
print('\n== Test-Hinweis ==')
clear_subs()
reset()
check('Ohne Geraet: 409', call(anna, 'post', '/push/test', headers=ah).status_code == 409)
subA, privA, authA = make_sub()
subscribe(anna, ah, subA)
r = call(anna, 'post', '/push/test', headers=ah)
check('Mit Geraet: 200, ein Hinweis geht raus', r.status_code == 200 and body(r).get('sent') == 1 and len(SENT) == 1, (r.status_code, len(SENT)))
s = SENT[0]
check('... an den gespeicherten Endpunkt', s['endpoint'] == subA['endpoint'])
h = s['headers']
check('... mit Authorization (vapid), Content-Encoding aes128gcm, TTL, Urgency', h['Authorization'].startswith('vapid t=') and h['Content-Encoding'] == 'aes128gcm'
      and h['TTL'] == str(push.TTL_SECONDS) and h['Urgency'] == 'normal' and h['Content-Type'] == 'application/octet-stream', h)
msg = json.loads(decrypt(s['body'], privA, authA))
check('... Inhalt laesst sich mit dem Geraete-Schluessel entschluesseln', msg.get('title') == 'Test von CrewKit', msg)
with app.app_context():
    row = PushSubscription.query.first()
    check('... Erfolg wird eingetragen (last_success_at, failures 0)', row.last_success_at is not None and row.failures == 0)

# ==================================================================================================================
print('\n== Hinweise aus der Glocke ==')
reset()
SECRET = 'Max hat deine Anfrage für „Sony FX3“ zugesagt. Treffpunkt: Musterstraße 5.'
bell(ANNA, 'user', 'Anfrage angenommen', SECRET, 'action', '/handle/agreements/5')
check('Glocke "action" -> genau ein Hinweis an Annas Geraet', len(SENT) == 1 and SENT[0]['endpoint'] == subA['endpoint'], len(SENT))
msg = json.loads(decrypt(SENT[0]['body'], privA, authA)) if SENT else {}
check('Hinweis: nur Ueberschrift und Ziel', msg.get('title') == 'Anfrage angenommen' and msg.get('url') == '/handle/agreements/5' and msg.get('body') == push.GENERIC_BODY, msg)
check('Hinweis: kein Name, kein Geraet, kein Ort aus dem Text der Glocke', not any(x in json.dumps(msg, ensure_ascii=False) for x in ('Max', 'Sony', 'Muster', 'FX3')), msg)
check('Der Dienst sieht den Text nie im Klartext (Koerper enthaelt die Ueberschrift nicht)', b'Anfrage angenommen' not in SENT[0]['body'])
for ntype, expect in (('info', 0), ('warning', 1), ('saved_search', 1), ('action', 1), ('irgendwas', 0), (None, 0)):
    reset()
    bell(ANNA, 'user', 'Titel', 'Text', ntype)
    check(f'Glocken-Art {ntype!r}: {"Hinweis" if expect else "kein Hinweis"}', len(SENT) == expect, len(SENT))
reset()
bell(KIRA, 'user', 'Titel', 'Text', 'action')
check('Person ohne Geraet: kein Hinweis', len(SENT) == 0)
reset()
for bad_url, want in (('https://evil.example/x', '/'), ('//evil.example/x', '/'), (None, '/'), ('/ok/pfad', '/ok/pfad'), ('javascript:alert(1)', '/')):
    got = json.loads(push.payload_for('T', bad_url)).get('url')
    check(f'Ziel {bad_url!r} -> {want!r} (nur Pfade der eigenen Seite)', got == want, got)
check('Ueberschrift wird auf 80 Zeichen gekuerzt', len(json.loads(push.payload_for('x' * 200, '/'))['title']) == 80)
os.environ.pop('VAPID_PRIVATE_KEY')
reset()
bell(ANNA, 'user', 'Titel', 'Text', 'action')
check('Ohne Schluessel auf dem Server: kein Hinweis, die Glocke gibt es trotzdem', len(SENT) == 0)
os.environ['VAPID_PRIVATE_KEY'] = KEY
with app.app_context():
    from models import SystemNotification
    check('Glocke ist angelegt (auch ohne Hinweis)', SystemNotification.query.filter_by(recipient_id=ANNA, recipient_type='user', title='Titel').count() >= 1)

print('\n-- Konto und Gegenstueck (gleiche E-Mail)')
with app.app_context():
    pair = None
    for u in User.query.filter(User.email_hash.isnot(None)).all():
        o = EquipmentOwner.query.filter_by(email_hash=u.email_hash).first()
        if o is not None:
            pair = (u.id, o.id)
            break
check('lokale Datenbank hat ein Nutzer-/Anbieter-Paar mit gleicher E-Mail (Schattenkonto)', pair is not None, pair)
UID, OID = pair
with app.app_context():
    check('accounts_for(Nutzer) enthaelt das Anbieter-Konto mit gleicher E-Mail', ('owner', OID) in push.accounts_for('user', UID))
    check('accounts_for(Anbieter) enthaelt das Nutzerkonto mit gleicher E-Mail', ('user', UID) in push.accounts_for('owner', OID))
    check('accounts_for enthaelt immer das Konto selbst', ('user', UID) in push.accounts_for('user', UID) and ('owner', OID) in push.accounts_for('owner', OID))
    check('accounts_for einer unbekannten Nummer: nur sie selbst', push.accounts_for('user', 999999) == {('user', 999999)})
clear_subs()
pu, ph = client('user', UID)
po, poh = client('owner', OID)
subscribe(pu, ph, make_sub()[0])
subscribe(po, poh, make_sub()[0])
reset()
bell(UID, 'user', 'Titel', 'Text', 'action')
check('Glocke fuer das Nutzerkonto geht auch aufs Geraet des Anbieter-Kontos derselben Person', len(SENT) == 2, len(SENT))
reset()
bell(OID, 'owner', 'Titel', 'Text', 'action')
check('Glocke fuer das Anbieter-Konto geht auch aufs Geraet des Nutzerkontos', len(SENT) == 2, len(SENT))
clear_subs()
subscribe(anna, ah, subA)
subscribe(Kira, kh, make_sub()[0])

print('\n-- Fehler und Fluten')
clear_subs()
subB, privB, authB = make_sub()
subscribe(anna, ah, subB)
sid = rows(account_type='user', account_id=ANNA)[0].id


def sub_state():
    with app.app_context():
        r_ = PushSubscription.query.get(sid)
        return None if r_ is None else (r_.failures, r_.last_success_at is not None)


for code in (410, 404):
    reset()
    CODE[0] = code
    clear_subs()
    subscribe(anna, ah, subB)
    sid = rows(account_type='user', account_id=ANNA)[0].id
    bell(ANNA, 'user', 'T', 'T', 'action')
    check(f'Dienst antwortet {code}: das Abo ist tot und wird geloescht', sub_state() is None, sub_state())
reset()
subscribe(anna, ah, subB)
sid = rows(account_type='user', account_id=ANNA)[0].id
CODE[0] = 500
for i in range(1, push.MAX_FAILURES):
    push._sent.clear()
    bell(ANNA, 'user', 'T', 'T', 'action')
    check(f'Fehler {i} von {push.MAX_FAILURES} in Folge: Abo bleibt, Zaehler {i}', sub_state() == (i, False), sub_state())
CODE[0] = 201
push._sent.clear()
bell(ANNA, 'user', 'T', 'T', 'action')
check('Ein Erfolg setzt den Fehler-Zaehler zurueck', sub_state() == (0, True), sub_state())
CODE[0] = 500
for _ in range(push.MAX_FAILURES):
    push._sent.clear()
    bell(ANNA, 'user', 'T', 'T', 'action')
check(f'{push.MAX_FAILURES} Fehler in Folge: Abo wird geloescht', sub_state() is None, sub_state())
for code in (429, 413, 0):
    clear_subs()
    subscribe(anna, ah, subB)
    sid = rows(account_type='user', account_id=ANNA)[0].id
    reset()
    CODE[0] = code
    bell(ANNA, 'user', 'T', 'T', 'action')
    check(f'Dienst antwortet {code}: Fehler gezaehlt, Abo bleibt', sub_state() == (1, False), sub_state())
reset()
CODE[0] = ConnectionError('Netz weg')
bell(ANNA, 'user', 'T', 'T', 'action')
check('Netzfehler beim Senden: gezaehlt, die Glocke ist trotzdem da, kein Absturz', sub_state() == (2, False), sub_state())
CODE[0] = 201
reset()
old_max = push.MAX_PER_HOUR
push.MAX_PER_HOUR = 3
for _ in range(5):
    bell(ANNA, 'user', 'T', 'T', 'action')
check('Fluten-Schutz: hoechstens MAX_PER_HOUR Hinweise je Geraet und Stunde', len(SENT) == 3, len(SENT))
push.MAX_PER_HOUR = old_max
reset()
clear_subs()
with app.app_context():
    evil = PushSubscription(account_type='user', account_id=ANNA, endpoint_hash=push.endpoint_hash('https://evil.example/x'), endpoint='https://evil.example/x',
                            p256dh=push.b64e(new_keys()[1]), auth=push.b64e(os.urandom(16)), device_label='x')
    db.session.add(evil)
    db.session.commit()
bell(ANNA, 'user', 'T', 'T', 'action')
check('Veraenderte Zeile mit fremder Adresse: es wird NICHTS gesendet, die Zeile wird geloescht', len(SENT) == 0 and not rows(account_type='user', account_id=ANNA),
      (len(SENT), len(rows())))

print('\n-- im Hintergrund (ohne SYNC)')
clear_subs()
reset()
subscribe(anna, ah, make_sub()[0])
push.SYNC = False
bell(ANNA, 'user', 'T', 'T', 'action')
for _ in range(40):
    if SENT:
        break
    time.sleep(0.1)
time.sleep(0.4)
push.SYNC = True
check('Hinweis geht im Hintergrund-Thread raus', len(SENT) == 1, len(SENT))
with app.app_context():
    check('... und das Ergebnis wird danach eingetragen', PushSubscription.query.first().last_success_at is not None)

# ==================================================================================================================
print('\n== Daten und Aufraeumen ==')
clear_subs()
subA, _, _ = make_sub()
subscribe(anna, ah, subA)
from core.data_export import build_export  # noqa: E402
with app.app_context():
    exp = build_export('user', ANNA)
exp = exp[0] if isinstance(exp, tuple) else exp
check('Daten-Download nennt die Geraete (ohne Endpunkt und Schluessel)', exp.get('hinweise_aufs_geraet') and exp['hinweise_aufs_geraet'][0].get('geraet') == 'Chrome · Android'
      and 'fcm.googleapis' not in json.dumps(exp, ensure_ascii=False) and subA['keys']['auth'] not in json.dumps(exp), exp.get('hinweise_aufs_geraet'))
with app.app_context():
    row = PushSubscription.query.first()
    row.last_seen_at = datetime.utcnow() - timedelta(days=push.PURGE_DAYS + 5)
    keep, _, _ = make_sub()
    db.session.commit()
subscribe(Kira, kh, make_sub()[0])
with app.app_context():
    n = push.purge_stale(log_fn=lambda *_: None)
check(f'Nachtjob: Geraet ohne Lebenszeichen seit {push.PURGE_DAYS} Tagen wird geloescht, das aktuelle bleibt', n == 1 and rows(account_type='user', account_id=KIRA) and not rows(account_type='user', account_id=ANNA),
      (n, len(rows())))
src = open('core/maintenance.py', encoding='utf-8').read()
check('Nachtjob hat den Schritt "Web-Push-Abos aufraeumen"', 'Web-Push-Abos aufraeumen' in src and 'purge_stale_push' in src)
with app.app_context():
    failed = maintenance.run_all_maintenance()
check('Gesamter Nachtjob laeuft ohne fehlgeschlagenen Schritt', not failed, failed)
subscribe(Kira, kh, make_sub()[0])
with sqlite3.connect('instance/app.db') as conn:
    conn.execute("INSERT INTO push_subscriptions (account_type, account_id, endpoint_hash, endpoint, p256dh, auth, failures) VALUES ('owner', ?, ?, 'x', 'x', 'x', 0)",
                 (SARA, 'h' * 64))
    conn.execute("INSERT INTO push_subscriptions (account_type, account_id, endpoint_hash, endpoint, p256dh, auth, failures) VALUES ('user', ?, ?, 'x', 'x', 'x', 0)",
                 (SARA, 'g' * 64))
from core.account_deletion import anonymize_account  # noqa: E402
with app.app_context():
    anonymize_account(User.query.get(SARA), 'user', notify=False)
    db.session.commit()
check('Konto loeschen: Geraete DIESES Kontos sind weg', not rows(account_type='user', account_id=SARA), len(rows(account_type='user', account_id=SARA)))
check('... das Anbieter-Konto mit gleicher Nummer behaelt seins (Nummern ueberschneiden sich)', len(rows(account_type='owner', account_id=SARA)) == 1)
check('... andere Konten bleiben unberuehrt', len(rows(account_type='user', account_id=KIRA)) >= 1)

# ==================================================================================================================
print('\n== Oberflaeche ==')
sw = open('../client/public/sw.js', encoding='utf-8').read()
check('Service Worker: push-Ereignis zeigt immer einen Hinweis (iOS verlangt das)', "addEventListener('push'" in sw and 'showNotification' in sw)
check('Service Worker: Klick oeffnet nur Adressen der eigenen Seite', "addEventListener('notificationclick'" in sw and 'self.location.origin' in sw)
check('Service Worker: speichert weiterhin nie Antworten von /api/', "'/api/'" in sw)
import shutil  # noqa: E402
import subprocess  # noqa: E402
node = shutil.which('node')
if node:
    done = subprocess.run([node, '../tools/sw_check.js'], capture_output=True, text=True, timeout=60)
    check('Service Worker: Push-Logik in einer Node-Sandbox geprueft (tools/sw_check.js: 21 Faelle)', done.returncode == 0, (done.stdout + done.stderr)[-300:])
else:
    check('Service Worker: node nicht installiert, Sandbox-Pruefung uebersprungen (tools/sw_check.js)', True)
for path in ('src/components/PushSettings.jsx', 'src/utils/push.js'):
    check(f'Datei vorhanden: client/{path}', os.path.exists('../client/' + path))

ok = all(results)
print(f"\n{sum(results)}/{len(results)} OK" if ok else f"\n{sum(results)}/{len(results)} -- FEHLER")
sys.exit(0 if ok else 1)
