#!/usr/bin/env python3
"""Schluessel ohne Ersatzwert (29.11.2026, vor der Veroeffentlichung des Codes): Ein fehlender oder leerer Schluessel
darf nie still durch einen leeren oder oeffentlich bekannten Wert ersetzt werden -- mit offenem Quellcode koennte sonst
jede Person Fingerabdruecke, Einladungs-Codes, Uebergabe-Codes oder Zahlungs-Meldungen faelschen. Zugleich bleiben die
Werte mit echtem Schluessel unveraendert (bestehende Konten, Einladungs-Links und Push-Abos gelten weiter).
NUR LOKAL, KEIN Netz, schreibt nichts in die Datenbank.

Aufruf (im Ordner EquipMe/server/):  ./venv/bin/python ../tools/secrets_check.py
"""
import hashlib
import hmac
import json
import os
import subprocess
import sys
import time
sys.path.insert(0, '.')
if os.environ.get('FLASK_ENV') == 'production' or not os.path.exists('instance/app.db'):
    sys.exit('Nur lokal im Ordner EquipMe/server/ ausfuehren.')
from datetime import datetime
from types import SimpleNamespace
from app import app
import core.rental_flow as rental_flow
from config import limiter
from core import handover, push
from encryption import hmac_email
from routes import listing_extras

limiter.enabled = False
results = []


def check(label, cond, detail=''):
    cond = bool(cond); results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {detail}'))


def raises(fn):
    try:
        value = fn()
    except RuntimeError:
        return True, ''
    return False, f'kein Fehler, Ergebnis {str(value)[:12]!r}'


def hexmac(key, message):
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def with_env(name, value, fn):
    old = os.environ.get(name)
    try:
        if value is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = value
        return fn()
    finally:
        if old is None:
            os.environ.pop(name, None)
        else:
            os.environ[name] = old


KEY = 'k' * 44
print('== E-Mail-Fingerabdruck und Push-Abo (FIELD_ENCRYPTION_KEY) ==')
for state, value in (('fehlt', None), ('leer', '')):
    ok, why = with_env('FIELD_ENCRYPTION_KEY', value, lambda: raises(lambda: hmac_email('a@example.org')))
    check(f'E-Mail-Fingerabdruck: Schluessel {state} -> Fehler', ok, why)
    ok, why = with_env('FIELD_ENCRYPTION_KEY', value, lambda: raises(lambda: push.endpoint_hash('https://push.example/x')))
    check(f'Push-Abo-Fingerabdruck: Schluessel {state} -> Fehler', ok, why)
check('E-Mail-Fingerabdruck mit Schluessel unveraendert',
      with_env('FIELD_ENCRYPTION_KEY', KEY, lambda: hmac_email(' A@Example.org ')) == hexmac(KEY.encode(), b'a@example.org'))
check('Push-Fingerabdruck mit Schluessel unveraendert',
      with_env('FIELD_ENCRYPTION_KEY', KEY, lambda: push.endpoint_hash('https://push.example/x'))
      == hexmac(KEY.encode(), b'push-endpoint:https://push.example/x'))

with app.app_context():
    old_jwt, old_secret = app.config['JWT_SECRET_KEY'], app.config.get('SECRET_KEY')
    try:
        print('\n== Uebergabe-Code (JWT_SECRET_KEY) ==')
        agreement = SimpleNamespace(id=1, user_id=2, owner_id=3, created_at=datetime(2026, 1, 1))
        app.config['JWT_SECRET_KEY'], app.config['SECRET_KEY'] = KEY, 'flask-' + KEY
        message = b'handover:1:2:3:2026-01-01T00:00:00'
        expected = int.from_bytes(hmac.new(KEY.encode(), message, hashlib.sha256).digest()[:8], 'big') % 10 ** handover.DIGITS
        check('Code mit Schluessel unveraendert', handover.code_for(agreement) == f'{expected:06d}')
        app.config['JWT_SECRET_KEY'], app.config['SECRET_KEY'] = '', None
        ok, why = raises(lambda: handover.code_for(agreement))
        check('Schluessel leer -> Fehler statt vorhersagbarem Code', ok, why)

        print('\n== Einladungs-Code ==')
        app.config['JWT_SECRET_KEY'], app.config['SECRET_KEY'] = KEY, 'flask-' + KEY
        want = '7-' + hexmac(('flask-' + KEY).encode(), b'ref-7')[:6]
        check('Mit FLASK_SECRET_KEY unveraendert (alte Links gelten weiter)', listing_extras.referral_code(7) == want,
              listing_extras.referral_code(7))
        app.config['SECRET_KEY'] = None
        forged = '7-' + hexmac(b'crewkit', b'ref-7')[:6]
        check('Ohne FLASK_SECRET_KEY nie der oeffentliche Ersatzwert', listing_extras.referral_code(7) != forged)
        check('... sondern der geheime JWT-Schluessel', listing_extras.referral_code(7) == '7-' + hexmac(KEY.encode(), b'ref-7')[:6])
        check('Mit dem Ersatzwert gefaelschter Code wird abgelehnt', listing_extras.user_from_code(forged) is None)
    finally:
        app.config['JWT_SECRET_KEY'], app.config['SECRET_KEY'] = old_jwt, old_secret

print('\n== Zahlungs-Meldung (WEBHOOK_SECRET) ==')


def webhook(secret_env, sign_with):
    payload = json.dumps({'id': 'evt_test', 'object': 'event', 'type': 'payment_intent.created', 'data': {'object': {}}})
    stamp = int(time.time())
    signature = f't={stamp},v1={hexmac(sign_with.encode(), f"{stamp}.{payload}".encode())}'

    def call():
        try:
            return app.test_client().post('/webhook', data=payload, headers={'stripe-signature': signature}).status_code
        except Exception as e:  # noqa: BLE001 -- Absturz des Servers zaehlt als Fehlschlag, nicht als Testabbruch
            return type(e).__name__
    return with_env('WEBHOOK_SECRET', secret_env, call)


old_flag = rental_flow.PAYMENTS_ENABLED
rental_flow.PAYMENTS_ENABLED = True
try:
    code = webhook(None, '')
    check('Geheimnis fehlt -> 503 (abgelehnt, kein Absturz)', code == 503, code)
    code = webhook('', '')
    check('Geheimnis leer -> mit leerem Schluessel gefaelschte Meldung abgelehnt (503)', code == 503, code)
    code = webhook('whs-lokal', '')
    check('Geheimnis gesetzt -> falsche Unterschrift 400', code == 400, code)
    code = webhook('whs-lokal', 'whs-lokal')
    check('Geheimnis gesetzt -> richtige Unterschrift 200', code == 200, code)
finally:
    rental_flow.PAYMENTS_ENABLED = old_flag

print('\n== FLASK_SECRET_KEY aus der Einstellungs-Datei ==')
child = '''
import os, sys
sys.path.insert(0, '.')
os.environ.pop('FLASK_SECRET_KEY', None)
import dotenv
dotenv.load_dotenv = lambda *a, **k: os.environ.setdefault('FLASK_SECRET_KEY', 'aus-der-datei')   # statt echter Datei
import config
print('geladen' if config.app.secret_key == 'aus-der-datei' else 'fehlt')
'''
run = subprocess.run([sys.executable, '-c', child], capture_output=True, text=True, timeout=60)
last = (run.stdout.strip().splitlines() or [''])[-1]
check('Der Server liest ihn erst nach dem Laden der Datei', last == 'geladen', last or run.stderr[-200:])

print(f'\n{sum(results)}/{len(results)} OK')
sys.exit(0 if all(results) else 1)
