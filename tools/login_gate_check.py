#!/usr/bin/env python3
"""Zugang erst nach der E-Mail-Bestaetigung (6.11.2026, Entscheidung Gruender: "nur nach Bestaetigung anmelden, vorher kein Zugriff"). NUR LOKAL,
kein Netz, keine echte Mail, sichert/stellt die DB wieder her.

Die Regel galt im Login schon seit 30.9. (routes/auth.py). Seit 6.11. gilt sie auch fuer JEDES Token (core/session_hooks.enforce_confirmed_email,
core/sessions.email_confirmed). Geprueft werden alle Wege, die zu einer Sitzung fuehren koennten:
  1. Registrierung: 201, kein Cookie, keine Sitzung
  2. Login: unbestaetigt -> 403 "unverified" (Nutzer- und reines Anbieter-Konto), kein Cookie; falsches Passwort wie unbekannte Adresse (keine Aufzaehlung)
  3. Fremde Registrierung erbt nichts von einem bestaetigten Anbieter-Konto mit gleicher Adresse (und sperrt es nicht aus)
  4. "Mail erneut senden" ohne Sitzung; Bestaetigungs-Link gibt KEINE Sitzung; danach Login geht
  5. Altes/fremdes Token eines unbestaetigten Kontos: 401 an jeder Stelle, Cookie wird geloescht; Ausnahmen (Login, Link-Wege, Registrierung) laufen weiter
  6. Shadow-Owner (Anbieter-Konto des bestaetigten Nutzerkontos) bleibt nutzbar; Admin-Bootstrap-Konto ausgenommen
  7. Passwort-Zuruecksetzen gibt keine Sitzung und bestaetigt nicht
  8. Waechter: nur bekannte Dateien stellen Tokens aus -- eine neue Stelle muss die Regel bewusst pruefen
Aufruf (im Ordner EquipMe/server/):  ./venv311/bin/python ../tools/login_gate_check.py
"""
import atexit
import os
import re
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta, timezone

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

from flask_jwt_extended import create_access_token  # noqa: E402

from app import app  # noqa: E402
from config import db, limiter  # noqa: E402
import core.mail as mail_mod  # noqa: E402
import routes.auth as ra  # noqa: E402
import routes.users as ru  # noqa: E402
from core.sessions import email_confirmed  # noqa: E402
from models import EquipmentOwner, User  # noqa: E402

limiter.enabled = False
results = []
SENT = []   # (Art, an, Text/Token) -- nichts geht wirklich raus (in .env.local steht ein echtes Mail-Passwort)
mail_mod.send_email = lambda to, subject, body: SENT.append(('mail', to, body)) or True
ra.send_email = lambda to, subject, body: SENT.append(('mail', to, body)) or True
ra.send_verification_email = lambda email, token, first: SENT.append(('verify', email, token)) or True
ru.send_verification_email = lambda email, token, first: SENT.append(('verify', email, token)) or True

PW, PW2, PW3 = 'Kamera leihen 2027 Ruhr', 'Wasser trinkt Lena 2028', 'Stativ tragen 2029 Koeln'
NOW = datetime.utcnow()


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def session_cookie(response):
    """Wert des gesetzten Sitzungs-Cookies ('' = geloescht, None = nicht angefasst)."""
    for header in response.headers.getlist('Set-Cookie'):
        if header.startswith('access_token_cookie='):
            return header.split(';')[0].split('=', 1)[1]
    return None


def token_client(kind, pid, mfa=True):
    c = app.test_client()
    with app.app_context():
        tok = create_access_token(identity={'id': pid, 'role': kind, 'is_super_admin': False},
                                  additional_claims={'session_start': datetime.now(timezone.utc).timestamp(), 'mfa': mfa})
    c.set_cookie('access_token_cookie', tok)
    return c


def new_user(label, verified, admin=False, password=PW):
    u = User(firstName='Gate', lastName='Test', email=f'gate-{label}@example.org', date_of_birth=datetime(1990, 1, 1).date(), postal_code='40213',
             _password_hash=password, accepted_terms_at=NOW, accepted_disclaimer_at=NOW, is_over_18_confirmed=True,
             email_verified_at=NOW if verified else None, is_admin=admin)
    db.session.add(u)
    db.session.flush()
    u.password_hash = u._password_hash
    return u


def new_owner(label, verified, password=PW2, email=None):
    o = EquipmentOwner(firstName='Gate', lastName='Anbieter', email=email or f'gate-{label}@example.org', postal_code='40213', _password_hash='x' * 20,
                       accepted_terms_at=NOW, email_verified_at=NOW if verified else None)
    db.session.add(o)
    db.session.flush()
    o.password_hash = password
    return o


def login(email, password, client=None):
    return (client or app.test_client()).post('/login', json={'email': email, 'password': password})


anon = app.test_client()

# ---------------------------------------------------------------------------------------------------------------------
print('\n== Konten fuer die Faelle anlegen ==')
with app.app_context():
    u_unv, u_ok = new_user('unv', False), new_user('ok', True)
    o_ok, o_unv = new_owner('ownerok', True), new_owner('ownerunv', False)
    u_sh = new_user('shadow', True)
    o_sh = new_owner('shadow', False, password=PW, email='gate-shadow@example.org')        # Shadow-Owner: Spalte nie selbst gesetzt
    u_att = new_user('attack', False, password=PW3)                                       # fremde Registrierung mit fremder Adresse ...
    o_att = new_owner('attack', True, password=PW2, email='gate-attack@example.org')      # ... bei bestaetigtem Anbieter-Konto
    a_unv = new_user('admin', False, admin=True)
    db.session.commit()
    ids = dict(u_unv=u_unv.id, u_ok=u_ok.id, o_ok=o_ok.id, o_unv=o_unv.id, u_sh=u_sh.id, o_sh=o_sh.id, u_att=u_att.id, o_att=o_att.id, a_unv=a_unv.id)
    check('email_confirmed: Nutzer unbestaetigt nein, bestaetigt ja', not email_confirmed(db.session.get(User, ids['u_unv'])) and email_confirmed(db.session.get(User, ids['u_ok'])))
    check('email_confirmed: Anbieter eigen bestaetigt ja, unbestaetigt nein', email_confirmed(db.session.get(EquipmentOwner, ids['o_ok']))
          and not email_confirmed(db.session.get(EquipmentOwner, ids['o_unv'])))
    check('email_confirmed: Shadow-Owner ueber das bestaetigte Nutzerkonto ja', email_confirmed(db.session.get(EquipmentOwner, ids['o_sh'])))
    check('email_confirmed: fremde Registrierung erbt NICHTS vom bestaetigten Anbieter-Konto', not email_confirmed(db.session.get(User, ids['u_att'])))
    check('email_confirmed: Admin ausgenommen (Bootstrap-Konto lief nie durch eine Mail)', email_confirmed(db.session.get(User, ids['a_unv'])))
    check('email_confirmed(None) nein', not email_confirmed(None))

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 1. Registrierung: kein Cookie, keine Sitzung ==')
SENT.clear()
body = {'firstName': 'Neu', 'lastName': 'Konto', 'email': 'gate-new@example.org', 'password': PW, 'postal_code': '40213', 'usage_purposes': '',
        'accepted_terms': True, 'accepted_disclaimer': True, 'has_liability_insurance': False, 'is_over_18_confirmed': True, 'website': '',
        'date_of_birth': '1990-01-01'}
r = anon.post('/users', json=body)
check('Registrierung 201', r.status_code == 201, (r.status_code, r.json))
check('… ohne Sitzungs-Cookie in der Antwort', session_cookie(r) is None, r.headers.getlist('Set-Cookie'))
check('… und danach keine Sitzung (/check_session 401)', anon.get('/check_session').status_code == 401)
verify_mail = next((m for m in SENT if m[0] == 'verify' and m[1] == 'gate-new@example.org'), None)
check('… Bestaetigungs-Mail unterwegs', verify_mail is not None, SENT)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 2. Login: erst nach der Bestaetigung ==')
r = login('gate-unv@example.org', PW)
check('Nutzer unbestaetigt, richtiges Passwort -> 403 "unverified"', r.status_code == 403 and (r.json or {}).get('unverified') is True, (r.status_code, r.json))
check('… mit verstaendlicher Meldung', 'bestätige zuerst deine E-Mail' in (r.json or {}).get('error', ''), r.json)
check('… und KEIN Cookie', session_cookie(r) is None)
r = login('gate-ownerunv@example.org', PW2)
check('Reines Anbieter-Konto unbestaetigt -> 403 "unverified", kein Cookie', r.status_code == 403 and (r.json or {}).get('unverified') is True and session_cookie(r) is None, (r.status_code, r.json))
r_wrong = login('gate-unv@example.org', 'falsches Passwort 123')
r_unknown = login('gar-nicht-da@example.org', 'falsches Passwort 123')
check('Falsches Passwort bei unbestaetigtem Konto = unbekannte Adresse (401, gleicher Text -- keine Aufzaehlung)',
      r_wrong.status_code == r_unknown.status_code == 401 and r_wrong.json == r_unknown.json, (r_wrong.json, r_unknown.json))
r = login('gate-ok@example.org', PW)
check('Bestaetigtes Nutzerkonto -> 200 mit Cookie', r.status_code == 200 and session_cookie(r), (r.status_code, r.json))
r = login('gate-ownerok@example.org', PW2)
check('Bestaetigtes reines Anbieter-Konto -> 200 mit Cookie', r.status_code == 200 and session_cookie(r), (r.status_code, r.json))

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 3. Fremde Registrierung mit der Adresse eines bestaetigten Anbieter-Kontos ==')
r = login('gate-attack@example.org', PW3)
check('Mit dem Passwort der fremden Registrierung: 403 (erbt keine Bestaetigung), kein Cookie', r.status_code == 403 and session_cookie(r) is None, (r.status_code, r.json))
r = login('gate-attack@example.org', PW2)
check('Das echte Anbieter-Konto kommt mit SEINEM Passwort weiter rein (nicht ausgesperrt)', r.status_code == 200 and session_cookie(r), (r.status_code, r.json))

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 4. Mail erneut senden ohne Sitzung, Link gibt keine Sitzung, danach Login ==')
SENT.clear()
fresh = app.test_client()
r = fresh.post('/resend-verification-email-public', json={'email': 'gate-unv@example.org'})
check('Erneut senden (kein Login noetig): 200', r.status_code == 200, (r.status_code, r.json))
mail_unv = next((m for m in SENT if m[0] == 'verify' and m[1] == 'gate-unv@example.org'), None)
check('… neue Bestaetigungs-Mail da', mail_unv is not None, SENT)
n_before = len(SENT)
generic = {fresh.post('/resend-verification-email-public', json={'email': e}).get_data(as_text=True) for e in ('gate-ok@example.org', 'gar-nicht-da@example.org', 'gate-unv@example.org')}
check('Antwort fuer bestaetigt / unbekannt / unbestaetigt ist gleich (keine Aufzaehlung)', len(generic) == 1, generic)
check('Fuer bestaetigte und unbekannte Adressen geht keine Mail raus', not [m for m in SENT[n_before:] if m[1] in ('gate-ok@example.org', 'gar-nicht-da@example.org')])
# Ein neuer Link macht den vorigen ungueltig: es zaehlt die LETZTE Mail an diese Adresse
tok = [m for m in SENT if m[0] == 'verify' and m[1] == 'gate-unv@example.org'][-1][2]
r = fresh.get(f'/verify-email/{tok}')
check('Link aus der Mail: 200', r.status_code == 200, (r.status_code, r.json))
check('… gibt KEINE Sitzung (kein Cookie, /check_session 401)', session_cookie(r) is None and fresh.get('/check_session').status_code == 401)
r = login('gate-unv@example.org', PW, fresh)
check('Danach Login: 200 mit Cookie', r.status_code == 200 and session_cookie(r), (r.status_code, r.json))
check('… und die Sitzung gilt (/check_session 200)', fresh.get('/check_session').status_code == 200)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 5. Token eines unbestaetigten Kontos (aelter, fremd, kuenftiger Weg): 401 ueberall ==')
with app.app_context():
    stale_user = new_user('stale', False)
    stale_other = new_user('stale2', False)
    db.session.commit()
    sid, sid2 = stale_user.id, stale_other.id
stale = token_client('user', sid)
r = stale.get('/check_session')
check('/check_session -> 401 "unverified"', r.status_code == 401 and (r.json or {}).get('unverified') is True, (r.status_code, r.json))
check('… das Cookie wird geloescht', session_cookie(r) == '', r.headers.getlist('Set-Cookie'))
for path in ('/my/notifications', '/my/threads', '/people?per_page=5'):
    c = token_client('user', sid)
    check(f'{path} -> 401', c.get(path).status_code == 401, c.get(path).status_code)
c = token_client('user', sid)
check('Schreibender Weg (PATCH /user/<id>) -> 401, nichts gespeichert', c.patch(f'/user/{sid}', json={'bio': 'Zugriff ohne Bestaetigung'}).status_code == 401)
with app.app_context():
    check('… die Spalte blieb leer', not db.session.get(User, sid).bio)
c = token_client('user', sid)
check('Auch eine OEFFENTLICHE Seite (/equipment) -> 401 mit dem alten Cookie ...', c.get('/equipment?per_page=1').status_code == 401)
check('… danach ist das Cookie weg: dieselbe Seite als Gast -> 200', c.get('/equipment?per_page=1').status_code == 200)
c = token_client('user', sid)
check('Ausnahme Login: ein Token eines unbestaetigten Kontos stoert die Anmeldung eines anderen Kontos nicht', login('gate-ok@example.org', PW, c).status_code == 200)
c = token_client('user', sid)
check('Ausnahme Abmelden -> 200', c.delete('/logout').status_code == 200)
c = token_client('user', sid)
check('Ausnahme Registrierung -> 201', c.post('/users', json={**body, 'email': 'gate-new2@example.org'}).status_code == 201)
c = token_client('user', sid)
check('Ausnahme Passwort vergessen -> 200', c.post('/forgot-password', json={'email': 'gate-unv@example.org'}).status_code == 200)
c = token_client('user', sid)
check('Ausnahme Mail erneut senden -> 200', c.post('/resend-verification-email-public', json={'email': 'gate-stale@example.org'}).status_code == 200)
c = token_client('user', sid2)
SENT.clear()
c.post('/resend-verification-email-public', json={'email': 'gate-stale2@example.org'})
tok2 = next(m[2] for m in SENT if m[0] == 'verify' and m[1] == 'gate-stale2@example.org')
r = c.get(f'/verify-email/{tok2}')
check('Ausnahme Bestaetigungs-Link: auch mit dem alten Cookie -> 200', r.status_code == 200, (r.status_code, r.json))
check('… danach gilt dasselbe Token (Konto ist jetzt bestaetigt): /check_session 200', c.get('/check_session').status_code == 200)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 6. Shadow-Owner und Admin ==')
check('Anbieter-Token des Shadow-Owners (Nutzerkonto bestaetigt): 200', token_client('owner', ids['o_sh']).get('/check_session').status_code == 200)
check('Nutzer-Token der fremden Registrierung (unbestaetigt): 401', token_client('user', ids['u_att']).get('/check_session').status_code == 401)
check('Anbieter-Token des bestaetigten Anbieter-Kontos derselben Adresse: 200', token_client('owner', ids['o_att']).get('/check_session').status_code == 200)
check('Reines Anbieter-Konto unbestaetigt (Token): 401', token_client('owner', ids['o_unv']).get('/check_session').status_code == 401)
check('Bestaetigtes Nutzerkonto (Token): 200', token_client('user', ids['u_ok']).get('/check_session').status_code == 200)
r = login('gate-admin@example.org', PW)
check('Admin-Bootstrap-Konto ohne Bestaetigung: kein "unverified" (weiter zur Zwei-Faktor-Stufe)', not (r.json or {}).get('unverified') and r.status_code in (200, 401), (r.status_code, r.json))
check('Admin-Token (Zwei-Faktor-Claim): Gate laesst durch', token_client('admin', ids['a_unv']).get('/check_session').status_code in (200, 401)
      and not (token_client('admin', ids['a_unv']).get('/check_session').json or {}).get('unverified'))

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 7. Passwort zuruecksetzen: weder Sitzung noch Bestaetigung ==')
SENT.clear()
with app.app_context():
    reset_user = new_user('reset', False)
    db.session.commit()
    reset_id = reset_user.id
anon2 = app.test_client()
anon2.post('/forgot-password', json={'email': 'gate-reset@example.org'})
reset_mail = next((m for m in SENT if m[0] == 'mail' and m[1] == 'gate-reset@example.org'), None)
tok_reset = re.search(r'/reset-password/(\S+)', reset_mail[2]).group(1) if reset_mail else ''
r = anon2.post(f'/reset-password/{tok_reset}', json={'new_password': PW2})
check('Zuruecksetzen 200 ...', r.status_code == 200, (r.status_code, r.json))
check('… ohne Cookie, keine Sitzung', session_cookie(r) is None and anon2.get('/check_session').status_code == 401)
check('… und das Konto bleibt unbestaetigt: Login mit dem neuen Passwort -> 403', login('gate-reset@example.org', PW2).status_code == 403)
with app.app_context():
    check('… Spalte email_verified_at leer', db.session.get(User, reset_id).email_verified_at is None)

# ---------------------------------------------------------------------------------------------------------------------
print('\n== 8. Waechter: wer stellt Sitzungen aus? ==')
issuers = set()
for root in ('routes', 'core', '.'):
    for name in sorted(os.listdir(root)):
        path = os.path.join(root, name)
        if not name.endswith('.py') or not os.path.isfile(path) or name.startswith(('seed_', 'reset_', 'migrate_')):   # Entwickler-Skripte: nie Teil der laufenden App
            continue
        text = open(path, encoding='utf-8').read()
        if re.search(r'\b(create_access_token|set_access_cookies)\(', text):
            issuers.add(path.replace('./', ''))
KNOWN = {'routes/auth.py': 'Login (verlangt Bestaetigung, Zeile "unverified")', 'core/sessions.py': 'verlaengert eine BESTEHENDE Sitzung',
         'core/session_hooks.py': 'verlaengert eine BESTEHENDE Sitzung (laeuft hinter dem Gate)'}
check('Nur bekannte Dateien stellen Tokens aus -- eine neue Stelle muss "nur nach Bestaetigung" bewusst pruefen und hier eingetragen werden',
      issuers <= set(KNOWN), sorted(issuers - set(KNOWN)))
src = open('routes/auth.py', encoding='utf-8').read()
check('routes/auth.py: Login verlangt die Bestaetigung ("unverified": True kommt vor dem Ausstellen)', src.index('"unverified": True') < src.index('return complete_login(account, kind)'))

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
