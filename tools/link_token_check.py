#!/usr/bin/env python3
"""Link-Token-Reihe (5.11.2026, F187-F189). NUR LOKAL, kein Netz, sichert/stellt die DB wieder her.

Hintergrund: Die Tabelle verification_tokens (Links in Mails: E-Mail bestaetigen, Passwort zuruecksetzen, E-Mail aendern,
Institution) hielt den Token und die E-Mail-Adresse im KLARTEXT -- an der Feld-Verschluesselung vorbei. Wer die DB las
(Sicherung, Fehler im Server), konnte offene Links benutzen und fand Adressen, auch von geloeschten Konten (Tokens wurden nie geloescht).
Jetzt gilt:
  - in der DB steht nur SHA-256(Token) (64 Hex-Zeichen); der Klartext steht nur in der Mail (vt.raw_token im Speicher)
  - der gespeicherte Hash oeffnet NICHTS (gesucht wird hash(Link-Token))
  - target_value ist verschluesselt (EncryptedString)
  - Alt-Zeilen werden beim Start nachgezogen, offene Links aus alten Mails gelten weiter
  - benutzte/abgelaufene Tokens: Nachtjob loescht sie nach 7 Tagen; Konto-Loeschung loescht alle Tokens des Kontos
Aufruf (im Ordner EquipMe/server/):  ./venv311/bin/python ../tools/link_token_check.py
"""
import atexit
import os
import re
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta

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
from config import db, limiter  # noqa: E402
from core import mail as mail_mod  # noqa: E402
from core.mail import (create_verification_token, find_verification_token, harden_link_tokens, hash_link_token,  # noqa: E402
                       purge_old_link_tokens)
from models import User, VerificationToken  # noqa: E402

limiter.enabled = False
results = []
SENT = []   # (Funktion, Empfaenger, Text)


def check(label, cond, detail=''):
    cond = bool(cond)
    results.append(cond)
    print(('  OK   ' if cond else '  FAIL ') + label + ('' if cond else f'   -> {str(detail)[:300]}'))


def raw_sql(sql, **params):
    with db.engine.connect() as conn:
        return conn.execute(db.text(sql), params).all()


# Mails abfangen: die Routen holen send_email / send_verification_email per Namen (from core.mail import ...)
import routes.auth as ra  # noqa: E402
import routes.users as ru  # noqa: E402
ru.send_verification_email = lambda email, token, first: SENT.append(('verify', email, token)) or True
ra.send_verification_email = lambda email, token, first: SENT.append(('verify', email, token)) or True
ra.send_email = lambda to, subject, body: SENT.append(('mail', to, body)) or True

anon = app.test_client()
EMAIL = 'tokentest@example.org'
PW = 'Kamera leihen 2027 Ruhr'
PW2 = 'Wasser trinkt Lena 2028'

print('\n== hash_link_token / find_verification_token: was als Token gilt ==')
check('hash: 64 Hex-Zeichen, immer gleich', re.fullmatch(r'[0-9a-f]{64}', hash_link_token('abc')) and hash_link_token('abc') == hash_link_token('abc'))
check('hash: anderer Text -> anderer Hash', hash_link_token('abc') != hash_link_token('abd'))
check('hash: kein Text -> Hash von "" (kein Fehler)', hash_link_token(None) == hash_link_token('') == hash_link_token(123))
with app.app_context():
    for bad in (None, '', 123, ['x'], {'a': 1}, b'abc', True, 'x' * 500):
        check(f'find({bad!r:.20}) -> None, kein Fehler', find_verification_token(bad) is None)

print('\n== Anlegen: in der DB steht nur der Hash, die E-Mail ist verschluesselt ==')
with app.app_context():
    user = User(firstName='Token', lastName='Test', email=EMAIL, date_of_birth=datetime(1990, 1, 1).date(), postal_code='40213',
                _password_hash=PW, accepted_terms_at=datetime.utcnow(), accepted_disclaimer_at=datetime.utcnow(), is_over_18_confirmed=True)
    db.session.add(user)
    user.password_hash = user._password_hash   # wie routes/users.py
    db.session.commit()
    UID = user.id
    vt = create_verification_token(user_id=UID, purpose='email_verify', target_value=EMAIL)
    raw, vt_id = vt.raw_token, vt.id
    check('raw_token: 43 Zeichen (token_urlsafe(32))', len(raw) == 43, len(raw))
    row = raw_sql('SELECT token, target_value FROM verification_tokens WHERE id=:i', i=vt_id)[0]
    check('DB-Spalte token ist hash(raw), nicht raw', row[0] == hash_link_token(raw) and row[0] != raw and len(row[0]) == 64, row[0][:20])
    check('DB-Spalte target_value ist verschluesselt (kein Klartext, "gAAAA...")', row[1].startswith('gAAAA') and EMAIL not in row[1], row[1][:20])
    check('ORM liest target_value wieder als Klartext', db.session.get(VerificationToken, vt_id).target_value == EMAIL)
    check('find(raw) findet die Zeile', find_verification_token(raw).id == vt_id)
    check('find(raw, richtiger Zweck) findet sie', find_verification_token(raw, 'email_verify').id == vt_id)
    check('find(raw, falscher Zweck) -> None', find_verification_token(raw, 'password_reset') is None)
    check('find(gespeicherter Hash) -> None (DB-Leck oeffnet nichts)', find_verification_token(row[0]) is None)
    check('raw_token ueberlebt ein weiteres commit (Sitzung laedt Spalten neu)', (db.session.commit() or True) and vt.raw_token == raw)

print('\n== Link in der Mail -> Route (bestaetigen): Klartext geht, Hash geht nicht ==')
stored_hash = hash_link_token(raw)
r = anon.get(f'/verify-email/{stored_hash}')
check('Route mit dem gespeicherten Hash -> 400 "Ungueltig"', r.status_code == 400 and 'Ungültig' in (r.json or {}).get('error', ''), (r.status_code, r.json))
r = anon.get('/verify-email/' + 'A' * 43)
check('Route mit erfundenem Token -> 400', r.status_code == 400, r.status_code)
r = anon.get(f'/verify-email/{raw}')
with app.app_context():
    verified = db.session.get(User, UID).email_verified_at is not None
check('Route mit dem Klartext -> 200, Konto bestaetigt', r.status_code == 200 and verified, (r.status_code, r.json))
r = anon.get(f'/verify-email/{raw}')
check('zweiter Aufruf -> 400 "bereits verwendet"', r.status_code == 400 and 'bereits' in (r.json or {}).get('error', ''), (r.status_code, r.json))

print('\n== Anmeldung ueber die echte Route (POST /users): Mail enthaelt den Klartext, DB den Hash ==')
SENT.clear()
body = {'firstName': 'Neu', 'lastName': 'Konto', 'email': 'tokensignup@example.org', 'password': PW, 'postal_code': '40213', 'usage_purposes': '',
        'accepted_terms': True, 'accepted_disclaimer': True, 'has_liability_insurance': False, 'is_over_18_confirmed': True, 'website': '',
        'date_of_birth': '1990-01-01'}
r = anon.post('/users', json=body)
mail = next((s for s in SENT if s[0] == 'verify' and s[1] == 'tokensignup@example.org'), None)
check('Anmeldung 201 und Bestaetigungs-Mail mit Token', r.status_code == 201 and mail and len(mail[2]) == 43, (r.status_code, SENT))
if mail:
    with app.app_context():
        check('DB kennt nur hash(Token), nie den Klartext', raw_sql('SELECT COUNT(*) FROM verification_tokens WHERE token=:t', t=mail[2])[0][0] == 0
              and raw_sql('SELECT COUNT(*) FROM verification_tokens WHERE token=:t', t=hash_link_token(mail[2]))[0][0] == 1)
    r = anon.get(f'/verify-email/{mail[2]}')
    check('Link aus der Mail bestaetigt das Konto (200)', r.status_code == 200, (r.status_code, r.json))

print('\n== Passwort vergessen: Link aus der Mail, Hash oeffnet nichts, Link gilt einmal ==')
SENT.clear()
r = anon.post('/forgot-password', json={'email': EMAIL})
reset_mail = next((s for s in SENT if s[0] == 'mail' and s[1] == EMAIL), None)
tok = re.search(r'/reset-password/(\S+)', reset_mail[2]).group(1) if reset_mail else ''
check('Reset-Mail mit Link (43 Zeichen)', r.status_code == 200 and len(tok) == 43, (r.status_code, SENT))
if tok:
    r = anon.post(f'/reset-password/{hash_link_token(tok)}', json={'new_password': PW2})
    check('Reset mit dem gespeicherten Hash -> 400', r.status_code == 400, (r.status_code, r.json))
    r = anon.post(f'/reset-password/{tok}', json={'new_password': PW2})
    with app.app_context():
        pw_ok = db.session.get(User, UID).authenticate(PW2)
    check('Reset mit dem Klartext -> 200, neues Passwort gilt', r.status_code == 200 and pw_ok, (r.status_code, r.json))
    r = anon.post(f'/reset-password/{tok}', json={'new_password': 'Noch ein Satz 2029 x'})
    check('Reset-Link ein zweites Mal -> 400', r.status_code == 400, (r.status_code, r.json))

print('\n== Alt-Zeilen (vor 5.11.): beim Start nachgezogen, offene Links gelten weiter ==')
LEGACY = 'altklartext' + 'q' * 32   # 43 Zeichen wie token_urlsafe(32)
with app.app_context():
    db.session.execute(db.text('INSERT INTO verification_tokens (token, purpose, user_id, target_value, created_at, expires_at) '
                               'VALUES (:t, :p, :u, :v, :c, :e)'),
                       {'t': LEGACY, 'p': 'email_verify', 'u': UID, 'v': 'legacy@example.org', 'c': datetime.utcnow(), 'e': datetime.utcnow() + timedelta(hours=5)})
    db.session.commit()
    check('Vorher: Klartext in der DB (Test-Zeile)', raw_sql('SELECT COUNT(*) FROM verification_tokens WHERE token=:t', t=LEGACY)[0][0] == 1)
    n_tok, n_val = harden_link_tokens(log=lambda *_: None)
    check('harden: 1 Token gehasht, 1 Wert verschluesselt (mind.)', n_tok >= 1 and n_val >= 1, (n_tok, n_val))
    check('Danach kein Klartext-Token mehr', raw_sql('SELECT COUNT(*) FROM verification_tokens WHERE length(token) != 64')[0][0] == 0)
    check('Danach kein Klartext in target_value', raw_sql("SELECT COUNT(*) FROM verification_tokens WHERE target_value IS NOT NULL AND target_value != '' "
                                                            "AND target_value NOT LIKE 'gAAAA%'")[0][0] == 0)
    legacy_row = find_verification_token(LEGACY)
    check('Der alte Link (Klartext aus der Mail) findet die Zeile weiter', legacy_row is not None and legacy_row.target_value == 'legacy@example.org')
    check('harden ist idempotent: zweiter Lauf aendert nichts', harden_link_tokens(log=lambda *_: None) == (0, 0))

print('\n== Aufraeumen: Nachtjob loescht benutzte/abgelaufene Tokens nach 7 Tagen ==')
now = datetime.utcnow()
with app.app_context():
    def mk(purpose, used_ago=None, expires_in=None):
        v = create_verification_token(user_id=UID, purpose=purpose, target_value='purge@example.org')
        row = db.session.get(VerificationToken, v.id)
        row.used_at = now - timedelta(days=used_ago) if used_ago is not None else None
        row.expires_at = now + timedelta(days=expires_in)
        db.session.commit()
        return v.id
    ids = {
        'benutzt vor 8 Tagen': (mk('purge_a', used_ago=8, expires_in=-6), False),
        'abgelaufen vor 8 Tagen, nie benutzt': (mk('purge_b', expires_in=-8), False),
        'benutzt vor 2 Tagen': (mk('purge_c', used_ago=2, expires_in=1), True),
        'abgelaufen vor 3 Tagen': (mk('purge_d', expires_in=-3), True),
        'offen, gilt noch 2 Tage': (mk('purge_e', expires_in=2), True),
    }
    n = purge_old_link_tokens()
    check('purge: mindestens die zwei alten Zeilen geloescht (die Test-DB hat auch alte Zeilen aus frueheren Laeufen)', n >= 2, n)
    for label, (tid, keep) in ids.items():
        check(f'{label}: ' + ('bleibt' if keep else 'weg'), (db.session.get(VerificationToken, tid) is not None) == keep)

print('\n== Konto-Loeschung: alle Tokens des Kontos sind weg (Art. 17 DSGVO) ==')
from core.account_deletion import anonymize_account  # noqa: E402
with app.app_context():
    mk('delete_me', expires_in=2)
    before = VerificationToken.query.filter_by(user_id=UID).count()
    other_before = VerificationToken.query.filter(VerificationToken.user_id != UID).count()
    anonymize_account(db.session.get(User, UID), 'user', notify=False)
    db.session.commit()
    after = VerificationToken.query.filter_by(user_id=UID).count()
    check('Tokens des Kontos vor dem Loeschen vorhanden', before >= 1, before)
    check('Tokens des Kontos nach dem Loeschen: 0', after == 0, after)
    check('Tokens anderer Konten bleiben', VerificationToken.query.filter(VerificationToken.user_id != UID).count() == other_before)
    check('Keine E-Mail-Adresse des Kontos mehr in der Tabelle', raw_sql("SELECT COUNT(*) FROM verification_tokens WHERE user_id=:u", u=UID)[0][0] == 0)

print(f"\n{sum(results)}/{len(results)} OK")
sys.exit(0 if all(results) else 1)
